"""Account management: money the school receives and spends outside of fees.

Fee income lives in billing (invoices + payments). This module covers
everything else: income such as uniform sales, expenses such as buying
desks, and the daily canteen collection. The finance reports combine
all three with fee payments so the bursar sees one picture.
"""
import os
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.utils import timezone

METHOD_CHOICES = [
    ('cash', 'Cash'),
    ('momo', 'Mobile Money'),
    ('bank', 'Bank Transfer'),
    ('cheque', 'Cheque'),
    ('card', 'Card'),
]


class IncomeType(models.Model):
    """A kind of non-fee income, e.g. Uniform sales."""
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=240, blank=True)
    is_active = models.BooleanField(default=True)
    gl_account = models.ForeignKey('GLAccount', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
                                   help_text='Ledger account (made automatically when empty).')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class ExpenseType(models.Model):
    """A kind of expense, e.g. Student desk purchase."""
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=240, blank=True)
    is_active = models.BooleanField(default=True)
    gl_account = models.ForeignKey('GLAccount', on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
                                   help_text='Ledger account (made automatically when empty).')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


def receipt_path(instance, filename):
    """Random file name: receipts are only served through the API, never by a guessable URL."""
    ext = os.path.splitext(filename)[1].lower()[:6]
    return f'finance/receipts/{uuid4().hex}{ext}'


class FinanceAccount(models.Model):
    """Where money is kept: the cash box, a bank account, a MoMo merchant wallet."""
    class Kind(models.TextChoices):
        CASH = 'cash', 'Cash / petty cash'
        BANK = 'bank', 'Bank account'
        MOMO = 'momo', 'Mobile money wallet'

    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CASH)
    bank_name = models.CharField(max_length=80, blank=True)
    account_number = models.CharField(max_length=40, blank=True)
    opening_balance = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    opening_date = models.DateField(default=timezone.localdate)
    methods = models.CharField(
        max_length=80, blank=True,
        help_text='Payment methods that land here by default, comma separated: cash,momo,bank,cheque,card.')
    gl_account = models.OneToOneField('GLAccount', on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='finance_account')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def method_list(self):
        return [m.strip() for m in self.methods.split(',') if m.strip()]


class Supplier(models.Model):
    """A person or company the school pays."""
    name = models.CharField(max_length=120, unique=True)
    contact_person = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.CharField(max_length=240, blank=True)
    tin = models.CharField('TIN', max_length=30, blank=True)
    notes = models.CharField(max_length=240, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Income(models.Model):
    """Money received, e.g. from uniform sales."""
    income_type = models.ForeignKey(IncomeType, on_delete=models.PROTECT, related_name='entries')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    received_from = models.CharField(max_length=120, blank=True)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash')
    reference = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=240, blank=True)
    term = models.ForeignKey('schoolsettings.Term', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='incomes')
    account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='incomes')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='incomes_recorded')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.income_type} · {self.amount} · {self.date}'


class ApprovedExpenseManager(models.Manager):
    """Expense.objects: only approved expenses, so every total and report
    ignores requests that are still waiting or were turned down."""
    def get_queryset(self):
        return super().get_queryset().filter(status='approved')


class Expense(models.Model):
    """Money paid out, e.g. for a student desk."""
    class Status(models.TextChoices):
        PENDING = 'pending', 'Waiting for approval'
        APPROVED = 'approved', 'Approved'
        REJECTED = 'rejected', 'Rejected'

    expense_type = models.ForeignKey(ExpenseType, on_delete=models.PROTECT, related_name='entries')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    paid_to = models.CharField(max_length=120, blank=True)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash')
    reference = models.CharField(max_length=80, blank=True, help_text='Receipt, cheque or transaction number.')
    description = models.CharField(max_length=240, blank=True)
    term = models.ForeignKey('schoolsettings.Term', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='expenses')
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name='expenses')
    account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='expenses')
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.APPROVED)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='expenses_approved')
    approved_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=240, blank=True)
    receipt = models.FileField(upload_to=receipt_path, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='expenses_recorded')
    created_at = models.DateTimeField(auto_now_add=True)

    all_objects = models.Manager()
    objects = ApprovedExpenseManager()

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.expense_type} · {self.amount} · {self.date}'


class CanteenCollection(models.Model):
    """Canteen / feeding money collected, usually daily per class."""
    date = models.DateField(default=timezone.localdate)
    school_class = models.ForeignKey('schoolsettings.SchoolClass', on_delete=models.SET_NULL,
                                     null=True, blank=True, related_name='canteen_collections')
    student = models.ForeignKey('students.Student', on_delete=models.SET_NULL, null=True, blank=True,
                                related_name='canteen_collections',
                                help_text='Leave empty when recording a class total.')
    pupils = models.PositiveSmallIntegerField(default=0, help_text='How many pupils paid.')
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    method = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash')
    notes = models.CharField(max_length=240, blank=True)
    term = models.ForeignKey('schoolsettings.Term', on_delete=models.SET_NULL, null=True, blank=True,
                             related_name='canteen_collections')
    account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, null=True, blank=True,
                                related_name='canteen_collections')
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='canteen_recorded')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'Canteen · {self.amount} · {self.date}'


class Transfer(models.Model):
    """Money moved between the school's own accounts, e.g. banking the cash box."""
    from_account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, related_name='transfers_out')
    to_account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, related_name='transfers_in')
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    date = models.DateField(default=timezone.localdate)
    reference = models.CharField(max_length=80, blank=True)
    note = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']

    def __str__(self):
        return f'{self.from_account} -> {self.to_account} · {self.amount}'


class Reconciliation(models.Model):
    """A bank (or cash) count compared with what the books say on a date."""
    account = models.ForeignKey(FinanceAccount, on_delete=models.CASCADE, related_name='reconciliations')
    statement_date = models.DateField()
    statement_balance = models.DecimalField(max_digits=14, decimal_places=2)
    book_balance = models.DecimalField(max_digits=14, decimal_places=2)
    notes = models.CharField(max_length=240, blank=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-statement_date', '-id']

    @property
    def difference(self):
        return self.statement_balance - self.book_balance


class Budget(models.Model):
    """Planned spending for an expense type in a term or a whole academic year."""
    expense_type = models.ForeignKey(ExpenseType, on_delete=models.CASCADE, related_name='budgets')
    term = models.ForeignKey('schoolsettings.Term', on_delete=models.CASCADE, null=True, blank=True,
                             related_name='budgets')
    academic_year = models.ForeignKey('schoolsettings.AcademicYear', on_delete=models.CASCADE, null=True,
                                      blank=True, related_name='budgets')
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    notes = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['expense_type__name']

    def __str__(self):
        return f'{self.expense_type} · {self.amount}'


class FinanceSettings(models.Model):
    """One row of school-wide accounting settings."""
    lock_date = models.DateField(null=True, blank=True,
                                 help_text='Books are closed up to and including this date: entries on or '
                                           'before it cannot be added, changed or deleted.')
    approval_threshold = models.DecimalField(
        max_digits=12, decimal_places=2, default=0,
        help_text='Expenses at or above this amount recorded by non-administrators wait for the head '
                  'or an administrator to approve them. 0 switches approval off.')
    sibling_order = models.CharField(
        max_length=12, default='eldest', choices=[('eldest', 'Eldest pays full fees'),
                                                  ('highest_fee', 'Highest fees pay full fees')],
        help_text='Which child in a family counts as the first (pays full fees).')
    sibling_stacks = models.BooleanField(
        default=True, help_text='Give the sibling discount on top of scholarships and other discounts. '
                                'When off, the child gets whichever is bigger.')
    gl_built_at = models.DateTimeField(null=True, blank=True,
                                       help_text='When the ledger was last rebuilt from the records.')
    updated_at = models.DateTimeField(auto_now=True)

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# ============================================================== double-entry books
class GLAccount(models.Model):
    """One account in the chart of accounts (general ledger)."""
    class Type(models.TextChoices):
        ASSET = 'asset', 'Asset'
        LIABILITY = 'liability', 'Liability'
        EQUITY = 'equity', 'Equity'
        INCOME = 'income', 'Income'
        EXPENSE = 'expense', 'Expense'

    code = models.CharField(max_length=10, unique=True)
    name = models.CharField(max_length=120)
    type = models.CharField(max_length=10, choices=Type.choices)
    system_key = models.CharField(max_length=60, blank=True, db_index=True,
                                  help_text='Set for accounts the system posts to; they cannot be deleted.')
    description = models.CharField(max_length=240, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['code']
        verbose_name = 'ledger account'

    def __str__(self):
        return f'{self.code} {self.name}'

    @property
    def debit_normal(self):
        return self.type in (self.Type.ASSET, self.Type.EXPENSE)


class JournalEntry(models.Model):
    """A balanced posting. Most are made automatically from fees, payments, income,
    expenses, payroll and assets; the bursar can add manual journals."""
    number = models.CharField(max_length=20, blank=True, db_index=True)
    date = models.DateField(default=timezone.localdate, db_index=True)
    memo = models.CharField(max_length=240, blank=True)
    source = models.CharField(max_length=30, default='manual', db_index=True,
                              help_text="What made it: manual, invoice, payment, expense, asset...")
    source_id = models.PositiveIntegerField(null=True, blank=True)
    kind = models.CharField(max_length=20, default='main')
    reference = models.CharField(max_length=80, blank=True)
    reversal_of = models.ForeignKey('self', on_delete=models.SET_NULL, null=True, blank=True, related_name='reversals')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-id']
        verbose_name_plural = 'journal entries'
        constraints = [models.UniqueConstraint(fields=['source', 'source_id', 'kind'],
                                               condition=~models.Q(source='manual'), name='uniq_journal_source')]

    def __str__(self):
        return f'{self.number} {self.memo}'

    @property
    def is_manual(self):
        return self.source == 'manual'


class JournalLine(models.Model):
    entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name='lines')
    account = models.ForeignKey(GLAccount, on_delete=models.PROTECT, related_name='lines')
    debit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    description = models.CharField(max_length=240, blank=True)
    student = models.ForeignKey('students.Student', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.account} Dr {self.debit} Cr {self.credit}'


# ============================================================== fixed assets
class AssetCategory(models.Model):
    """A group of assets depreciated the same way, e.g. Furniture, Computers, Vehicles."""
    class Method(models.TextChoices):
        STRAIGHT = 'straight_line', 'Straight line'
        REDUCING = 'reducing_balance', 'Reducing balance'

    name = models.CharField(max_length=80, unique=True)
    method = models.CharField(max_length=20, choices=Method.choices, default=Method.STRAIGHT)
    useful_life_years = models.DecimalField(max_digits=5, decimal_places=2, default=5,
                                            help_text='Straight line: years over which the cost is spread.')
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2, default=20,
                                       help_text='Reducing balance: yearly rate on the book value.')
    gl_account = models.ForeignKey(GLAccount, on_delete=models.PROTECT, null=True, blank=True, related_name='+',
                                   help_text='Ledger account for the cost of these assets (made automatically).')
    notes = models.CharField(max_length=240, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'asset categories'

    def __str__(self):
        return self.name


class FixedAsset(models.Model):
    """Something the school owns and uses for more than a year: desks, computers, a bus."""
    class Funding(models.TextChoices):
        CASH = 'cash', 'Paid from a school account'
        PAYABLE = 'payable', 'Bought on credit (owed to supplier)'
        EXISTING = 'existing', 'Already owned (opening register)'
        DONATED = 'donated', 'Donated / gift'

    class Status(models.TextChoices):
        ACTIVE = 'active', 'In use'
        DISPOSED = 'disposed', 'Sold / disposed'
        WRITTEN_OFF = 'written_off', 'Written off (lost, broken, stolen)'

    tag = models.CharField(max_length=20, unique=True, blank=True)
    name = models.CharField(max_length=160)
    category = models.ForeignKey(AssetCategory, on_delete=models.PROTECT, related_name='assets')
    description = models.CharField(max_length=240, blank=True)
    serial_no = models.CharField(max_length=80, blank=True)
    location = models.CharField(max_length=120, blank=True)
    custodian = models.CharField(max_length=120, blank=True, help_text='Who looks after it.')
    supplier = models.ForeignKey(Supplier, on_delete=models.SET_NULL, null=True, blank=True, related_name='assets')
    purchase_date = models.DateField(default=timezone.localdate)
    cost = models.DecimalField(max_digits=14, decimal_places=2)
    residual_value = models.DecimalField(max_digits=14, decimal_places=2, default=0,
                                         help_text='What it should still be worth at the end of its life.')
    method = models.CharField(max_length=20, choices=AssetCategory.Method.choices, blank=True,
                              help_text='Leave empty to use the category method.')
    useful_life_years = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    rate_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    funding = models.CharField(max_length=10, choices=Funding.choices, default=Funding.CASH)
    paid_from = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    method_paid = models.CharField(max_length=10, choices=METHOD_CHOICES, default='cash')
    opening_depreciation = models.DecimalField(
        max_digits=14, decimal_places=2, default=0,
        help_text='Already-owned assets: depreciation built up before they were added here.')
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    disposal_date = models.DateField(null=True, blank=True)
    disposal_proceeds = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    disposal_account = models.ForeignKey(FinanceAccount, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    disposal_note = models.CharField(max_length=240, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['tag']

    def __str__(self):
        return f'{self.tag} {self.name}'

    def save(self, *args, **kwargs):
        if not self.tag:
            from billing.models import next_number
            self.tag = next_number(FixedAsset, 'tag', 'FA-', 5)
        super().save(*args, **kwargs)

    @property
    def dep_method(self):
        return self.method or self.category.method

    @property
    def life_years(self):
        return self.useful_life_years or self.category.useful_life_years

    @property
    def rate(self):
        return self.rate_percent if self.rate_percent is not None else self.category.rate_percent


class DepreciationRun(models.Model):
    """Depreciation charged for one month across all assets."""
    period = models.DateField(unique=True, help_text='Last day of the month depreciated.')
    total = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    run_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-period']

    def __str__(self):
        return f'Depreciation {self.period:%b %Y}'


class Depreciation(models.Model):
    run = models.ForeignKey(DepreciationRun, on_delete=models.CASCADE, related_name='lines')
    asset = models.ForeignKey(FixedAsset, on_delete=models.CASCADE, related_name='depreciations')
    period = models.DateField()
    amount = models.DecimalField(max_digits=14, decimal_places=2)

    class Meta:
        ordering = ['period']
        unique_together = [('asset', 'period')]
