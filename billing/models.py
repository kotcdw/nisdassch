from decimal import Decimal
from django.db import models
from django.db.models import Q
from django.conf import settings
from django.utils import timezone
from schoolsettings.models import Term, SchoolClass


def next_number(model, field, prefix, width):
    """Next sequential number like RCT-000123 for `model.field`."""
    last = (model.objects.filter(**{f'{field}__startswith': prefix})
            .order_by('-id').values_list(field, flat=True).first())
    n = 1
    if last:
        try:
            n = int(last[len(prefix):]) + 1
        except ValueError:
            n = model.objects.filter(**{f'{field}__startswith': prefix}).count() + 1
    return f'{prefix}{n:0{width}d}'


# ---------------------------------------------------------------- fee catalog

FEE_CATEGORY_CHOICES = [
    ('tuition',  'Tuition'),
    ('exam',     'Examination'),
    ('pta',      'PTA Dues'),
    ('ict',      'ICT Levy'),
    ('sports',   'Sports'),
    ('uniform',  'Uniform'),
    ('books',    'Books / Stationery'),
    ('feeding',  'Feeding'),
    ('transport','Transport'),
    ('other',    'Other'),
]


class FeeItem(models.Model):
    name = models.CharField(max_length=120)
    category = models.CharField(max_length=20, choices=FEE_CATEGORY_CHOICES, default='tuition')
    amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, null=True, blank=True,
        related_name='fee_items',
        help_text='Leave empty to apply to all classes.')
    is_recurring_per_term = models.BooleanField(default=True)
    is_optional = models.BooleanField(
        default=False,
        help_text='Optional fees (bus, boarding, lunch...) are billed only to students who opted in.')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['category', 'name']

    def __str__(self):
        return f'{self.name} · GHS {self.amount}'


# ---------------------------------------------------------------- invoices

INV_STATUS_CHOICES = [
    ('draft', 'Draft'),
    ('issued','Issued'),
    ('partial','Partially paid'),
    ('paid','Paid'),
    ('overdue','Overdue'),
    ('cancelled','Cancelled'),
]


class Invoice(models.Model):
    number = models.CharField(max_length=30, unique=True, blank=True)
    student = models.ForeignKey('students.Student', on_delete=models.PROTECT, related_name='invoices')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='invoices')
    issue_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=INV_STATUS_CHOICES, default='draft')
    total_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    sibling_discount = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                           help_text='Part of the discount that is the automatic sibling discount.')
    amount_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    notes = models.TextField(blank=True)
    cancel_reason = models.CharField(max_length=240, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-issue_date', '-id']

    def __str__(self):
        return f'{self.number} · {self.student}'

    @property
    def balance(self):
        return self.total_amount - self.discount_amount - self.amount_paid

    def due_by(self, day=None, plan=None):
        """How much of this bill should have been paid by `day` (default today),
        following the term's instalment plan, or the due date when there is none."""
        day = day or timezone.localdate()
        payable = self.total_amount - self.discount_amount
        if plan is None:
            plan = list(FeeInstallment.objects.filter(term_id=self.term_id))
        if plan:
            pct = sum((i.percent for i in plan if i.due_date <= day), Decimal('0'))
            return min(payable, (payable * pct / Decimal('100')).quantize(Decimal('0.01')))
        if self.due_date and self.due_date <= day:
            return payable
        return Decimal('0')

    def overdue_amount(self, day=None, plan=None):
        if self.status in ('cancelled', 'draft'):
            return Decimal('0')
        return max(Decimal('0'), self.due_by(day, plan) - self.amount_paid)

    @property
    def status_colour(self):
        return {'draft':'#64748b','issued':'#6366f1','partial':'#f59e0b',
                'paid':'#10b981','overdue':'#ef4444','cancelled':'#94a3b8'}.get(self.status,'#64748b')

    def recompute_totals(self):
        self.total_amount = sum((l.amount * l.quantity for l in self.lines.all()), Decimal('0'))
        if self.discount_amount < 0:
            self.discount_amount = Decimal('0')
        if self.discount_amount > self.total_amount:
            self.discount_amount = self.total_amount
        if self.sibling_discount > self.discount_amount:
            self.sibling_discount = self.discount_amount
        paid = sum((p.amount for p in self.payments.filter(status='completed')), Decimal('0'))
        refunded = sum((r.amount for r in Refund.objects.filter(payment__invoice=self)), Decimal('0'))
        self.amount_paid = paid - refunded
        payable = self.total_amount - self.discount_amount
        if self.status == 'cancelled':
            pass
        elif self.amount_paid >= payable and payable > 0:
            self.status = 'paid'
        elif self.amount_paid > 0:
            self.status = 'partial'
        elif self.status in ('issued', 'draft', 'overdue', 'paid', 'partial') and self.due_date and self.due_date < timezone.localdate():
            self.status = 'overdue'
        elif self.status in ('paid', 'partial', 'overdue'):
            self.status = 'issued'
        self.save(update_fields=['total_amount','discount_amount','sibling_discount','amount_paid','status','updated_at'])

    def save(self, *args, **kwargs):
        if not self.number:
            # next sequence like INV-00001
            last = Invoice.objects.exclude(number='').order_by('-id').first()
            n = 1
            if last and last.number and last.number.startswith('INV-'):
                try: n = int(last.number.split('-')[1]) + 1
                except Exception: pass
            self.number = f'INV-{n:05d}'
        super().save(*args, **kwargs)


class InvoiceLine(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='lines')
    fee_item = models.ForeignKey(FeeItem, on_delete=models.SET_NULL, null=True, blank=True)
    description = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveSmallIntegerField(default=1)

    @property
    def line_total(self):
        return self.amount * self.quantity


# ---------------------------------------------------------------- payments

PAY_METHOD_CHOICES = [
    ('momo','Mobile Money'),
    ('cash','Cash'),
    ('bank','Bank Transfer'),
    ('cheque','Cheque'),
    ('card','Card'),
    ('credit','Student credit'),
]

PAY_STATUS_CHOICES = [
    ('pending','Pending'),
    ('completed','Completed'),
    ('failed','Failed'),
    ('refunded','Refunded'),
]


class Payment(models.Model):
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='payments')
    receipt_no = models.CharField(max_length=20, blank=True, db_index=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=PAY_METHOD_CHOICES, default='momo')
    reference = models.CharField(max_length=80, blank=True,
                                 help_text='Txn ID, cheque number, bank ref…')
    status = models.CharField(max_length=20, choices=PAY_STATUS_CHOICES, default='pending')
    paid_at = models.DateTimeField(default=timezone.now)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['-paid_at']

    def __str__(self):
        return f'{self.invoice.number} · {self.get_method_display()} · GHS {self.amount}'

    def save(self, *args, **kwargs):
        if not self.receipt_no:
            self.receipt_no = next_number(Payment, 'receipt_no', 'RCT-', 6)
        super().save(*args, **kwargs)

    @property
    def refunded(self):
        return sum((r.amount for r in self.refunds.all()), Decimal('0'))

    @property
    def status_colour(self):
        return {'pending':'#f59e0b','completed':'#10b981','failed':'#ef4444','refunded':'#64748b'}.get(self.status,'#64748b')


# ---------------------------------------------------------------- Mobile Money

MOMO_PROVIDERS = [
    ('mtn','MTN Mobile Money'),
    ('vodafone','Vodafone Cash'),
    ('airteltigo','AirtelTigo Money'),
]


class MomoTransaction(models.Model):
    payment = models.OneToOneField(Payment, on_delete=models.CASCADE,
                                   related_name='momo', null=True, blank=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='momo_requests')
    provider = models.CharField(max_length=20, choices=MOMO_PROVIDERS, default='mtn')
    phone = models.CharField(max_length=20)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    transaction_id = models.CharField(max_length=64, unique=True)
    hubtel_ref = models.CharField(max_length=80, blank=True)
    status = models.CharField(max_length=20, default='pending')
    response_code = models.CharField(max_length=10, blank=True)
    response_message = models.CharField(max_length=200, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.transaction_id} · {self.get_provider_display()} · {self.phone}'


class FeeDiscount(models.Model):
    """A scholarship, bursary or fee waiver attached to a student."""
    class Kind(models.TextChoices):
        PERCENT = 'percent', 'Percentage'
        FIXED = 'fixed', 'Fixed amount'

    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='fee_discounts')
    term = models.ForeignKey(Term, on_delete=models.SET_NULL, null=True, blank=True, related_name='fee_discounts')
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PERCENT)
    value = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    reason = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} · {self.student.full_name}'

    def amount_for(self, gross):
        gross = Decimal(gross or 0)
        if self.kind == self.Kind.PERCENT:
            return (gross * Decimal(self.value) / Decimal('100')).quantize(Decimal('0.01'))
        return min(gross, Decimal(self.value)).quantize(Decimal('0.01'))


def apply_discounts_to_invoice(invoice, family_index=None):
    """Apply the student's scholarships/discounts and the automatic sibling discount
    for this invoice's term, then recompute totals."""
    from finance.models import FinanceSettings
    q = Q(is_active=True, student=invoice.student) & (Q(term=invoice.term) | Q(term__isnull=True))
    lines = list(invoice.lines.select_related('fee_item'))
    gross = sum((l.amount * l.quantity for l in lines), Decimal('0'))
    total_discount = Decimal('0')
    for d in FeeDiscount.objects.filter(q):
        if d.kind == FeeDiscount.Kind.PERCENT:
            total_discount += gross * Decimal(d.value) / Decimal('100')
        else:
            total_discount += Decimal(d.value)
    sibling = Decimal('0')
    if invoice.status != 'cancelled':
        from billing.siblings import sibling_discount_for
        sibling = sibling_discount_for(invoice.student, lines, family_index)
    if sibling > 0:
        if FinanceSettings.get().sibling_stacks:
            total_discount += sibling
        elif sibling > total_discount:
            total_discount = sibling
        else:
            sibling = Decimal('0')
    invoice.discount_amount = min(gross, max(Decimal('0'), total_discount)).quantize(Decimal('0.01'))
    invoice.sibling_discount = min(sibling, invoice.discount_amount).quantize(Decimal('0.01'))
    invoice.recompute_totals()
    return invoice


# ---------------------------------------------------------------- sibling discount

class SiblingDiscountRule(models.Model):
    """Automatic discount for brothers and sisters, e.g. 2nd child 10%, 3rd child and later 15%."""
    class Kind(models.TextChoices):
        PERCENT = 'percent', 'Percentage'
        FIXED = 'fixed', 'Fixed amount'

    class AppliesTo(models.TextChoices):
        ALL = 'all', 'Whole bill'
        TUITION = 'tuition', 'Tuition only'

    child_number = models.PositiveSmallIntegerField(
        unique=True, help_text='2 = second child. Applies to this child and later ones unless a later rule exists.')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PERCENT)
    value = models.DecimalField(max_digits=10, decimal_places=2)
    applies_to = models.CharField(max_length=10, choices=AppliesTo.choices, default=AppliesTo.ALL)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['child_number']

    def __str__(self):
        return f'Child {self.child_number}: {self.value}{"%" if self.kind == "percent" else ""}'

    def amount_for(self, base):
        base = Decimal(base or 0)
        if self.kind == self.Kind.PERCENT:
            return (base * Decimal(self.value) / Decimal('100')).quantize(Decimal('0.01'))
        return min(base, Decimal(self.value)).quantize(Decimal('0.01'))


class FamilyLink(models.Model):
    """Manual family settings for a student: join a family by code, or leave sibling discounts out."""
    student = models.OneToOneField('students.Student', on_delete=models.CASCADE, related_name='family_link')
    family_code = models.CharField(max_length=30, blank=True,
                                   help_text='Students with the same code are siblings, even without a shared guardian.')
    exclude = models.BooleanField(default=False, help_text='Not counted as a sibling and gets no sibling discount.')
    note = models.CharField(max_length=160, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.student} · {self.family_code or "-"}'


# ---------------------------------------------------------------- optional fees

class StudentFeeItem(models.Model):
    """A student who takes an optional fee item (bus, boarding, lunch...)."""
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='optional_fees')
    fee_item = models.ForeignKey(FeeItem, on_delete=models.CASCADE, related_name='subscribers')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('student', 'fee_item')]
        ordering = ['fee_item__name']

    def __str__(self):
        return f'{self.student} · {self.fee_item.name}'


# ---------------------------------------------------------------- instalments & late fees

class FeeInstallment(models.Model):
    """Part of a term's fees due by a date, e.g. 50% by week 2, 50% by mid-term."""
    term = models.ForeignKey(Term, on_delete=models.CASCADE, related_name='fee_installments')
    label = models.CharField(max_length=60)
    due_date = models.DateField()
    percent = models.DecimalField(max_digits=5, decimal_places=2,
                                  help_text='Share of the bill due by this date. A term\'s rows add up to 100.')

    class Meta:
        ordering = ['term', 'due_date']

    def __str__(self):
        return f'{self.label} · {self.percent}% by {self.due_date}'


class LateFeeRule(models.Model):
    """A fine added to bills that are behind on payment."""
    class Kind(models.TextChoices):
        FIXED = 'fixed', 'Fixed amount'
        PERCENT = 'percent', 'Percent of overdue amount'

    name = models.CharField(max_length=80, default='Late payment fee')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.FIXED)
    value = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    grace_days = models.PositiveSmallIntegerField(default=7, help_text='Days after a due date before the fine applies.')
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    def amount_for(self, overdue):
        if self.kind == self.Kind.PERCENT:
            return (Decimal(overdue) * self.value / Decimal('100')).quantize(Decimal('0.01'))
        return Decimal(self.value)


class LateFeeCharge(models.Model):
    """One fine charged on one bill for one missed due date (so it is never charged twice)."""
    invoice = models.ForeignKey(Invoice, on_delete=models.CASCADE, related_name='late_fees')
    rule = models.ForeignKey(LateFeeRule, on_delete=models.CASCADE, related_name='charges')
    installment = models.ForeignKey(FeeInstallment, on_delete=models.SET_NULL, null=True, blank=True)
    due_date = models.DateField()
    line = models.OneToOneField(InvoiceLine, on_delete=models.SET_NULL, null=True, blank=True)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [('invoice', 'rule', 'due_date')]


# ---------------------------------------------------------------- refunds and credit

class Refund(models.Model):
    """Money given back on a payment, in cash/MoMo/bank or onto the student's credit."""
    payment = models.ForeignKey(Payment, on_delete=models.CASCADE, related_name='refunds')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=PAY_METHOD_CHOICES, default='cash',
                              help_text="'Student credit' keeps the money on the student's account.")
    reference = models.CharField(max_length=80, blank=True)
    reason = models.CharField(max_length=240)
    refunded_at = models.DateTimeField(default=timezone.now)
    refunded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['-refunded_at']

    def __str__(self):
        return f'Refund {self.amount} on {self.payment.receipt_no}'


class CreditEntry(models.Model):
    """Movements on a student's credit (advance payments / overpayments).

    Positive amounts add credit, negative amounts use it up. The balance is the sum.
    """
    class Kind(models.TextChoices):
        DEPOSIT = 'deposit', 'Advance payment'
        OVERPAYMENT = 'overpayment', 'Overpayment'
        REFUND = 'refund', 'Refund kept as credit'
        APPLIED = 'applied', 'Used on a bill'
        PAYOUT = 'payout', 'Paid back to parent'
        ADJUSTMENT = 'adjustment', 'Adjustment'

    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='credit_entries')
    kind = models.CharField(max_length=20, choices=Kind.choices)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    method = models.CharField(max_length=20, choices=PAY_METHOD_CHOICES, blank=True,
                              help_text='How the money came in or went out (deposits and payouts only).')
    reference = models.CharField(max_length=80, blank=True)
    receipt_no = models.CharField(max_length=20, blank=True, db_index=True)
    invoice = models.ForeignKey(Invoice, on_delete=models.SET_NULL, null=True, blank=True, related_name='credit_entries')
    payment = models.ForeignKey(Payment, on_delete=models.SET_NULL, null=True, blank=True, related_name='credit_entries')
    note = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.get_kind_display()} {self.amount} · {self.student}'

    def save(self, *args, **kwargs):
        if not self.receipt_no and self.kind in (self.Kind.DEPOSIT, self.Kind.OVERPAYMENT):
            self.receipt_no = next_number(CreditEntry, 'receipt_no', 'ADV-', 6)
        super().save(*args, **kwargs)

    # cash that actually came in (+) or went out (-) of the school
    @property
    def is_cash(self):
        return self.kind in (self.Kind.DEPOSIT, self.Kind.OVERPAYMENT, self.Kind.PAYOUT)


def student_credit(student_id):
    from django.db.models import Sum
    return CreditEntry.objects.filter(student_id=student_id).aggregate(s=Sum('amount'))['s'] or Decimal('0')
