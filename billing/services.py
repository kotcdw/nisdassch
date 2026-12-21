"""Billing actions shared by the API views: billing a student, late fees, credit."""
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from billing.models import (
    CreditEntry, FeeInstallment, FeeItem, Invoice, InvoiceLine, LateFeeCharge, LateFeeRule, Payment,
    StudentFeeItem, apply_discounts_to_invoice, student_credit,
)

Z = Decimal('0')


def fee_items_for(student, fee_items=None, optional_ids=None):
    """The active fee items that apply to this student: class-wide ones plus optional ones they take."""
    fee_items = fee_items if fee_items is not None else list(FeeItem.objects.filter(is_active=True))
    if optional_ids is None:
        optional_ids = set(StudentFeeItem.objects.filter(student=student).values_list('fee_item_id', flat=True))
    out = []
    for f in fee_items:
        if f.school_class_id and f.school_class_id != student.school_class_id:
            continue
        if f.is_optional and f.id not in optional_ids:
            continue
        out.append(f)
    return out


@transaction.atomic
def bill_student(student, term, fee_items=None, optional_ids=None, user=None, use_credit=True, family_index=None):
    """Create one term invoice with the student's fee items, discounts, instalment
    due date and any credit the student has. Returns the invoice."""
    plan = list(FeeInstallment.objects.filter(term=term).order_by('due_date'))
    inv = Invoice.objects.create(student=student, term=term, status='issued', total_amount=Z, created_by=user,
                                 due_date=plan[-1].due_date if plan else None)
    for f in fee_items_for(student, fee_items, optional_ids):
        InvoiceLine.objects.create(invoice=inv, fee_item=f, description=f.name, amount=f.amount, quantity=1)
    apply_discounts_to_invoice(inv, family_index)
    if use_credit:
        apply_credit(inv, user)
    return inv


@transaction.atomic
def apply_credit(invoice, user=None):
    """Use the student's credit to pay this invoice as far as it goes. Returns the amount used."""
    if invoice.status == 'cancelled':
        return Z
    available = student_credit(invoice.student_id)
    use = min(available, invoice.balance)
    if use <= 0:
        return Z
    p = Payment.objects.create(invoice=invoice, amount=use, method='credit', status='completed',
                               received_by=user, reference='Student credit', notes='Paid from student credit')
    CreditEntry.objects.create(student=invoice.student, kind=CreditEntry.Kind.APPLIED, amount=-use,
                               invoice=invoice, payment=p, created_by=user, note=f'Used on {invoice.number}')
    invoice.recompute_totals()
    return use


def _due_points(invoice, plan):
    """[(installment or None, due_date, cumulative amount due by then)]"""
    payable = invoice.total_amount - invoice.discount_amount
    if plan:
        pts, pct = [], Z
        for i in plan:
            pct += i.percent
            pts.append((i, i.due_date, min(payable, (payable * pct / Decimal('100')).quantize(Decimal('0.01')))))
        return pts
    if invoice.due_date:
        return [(None, invoice.due_date, payable)]
    return []


def late_fee_candidates(day=None):
    """What applying late fees today would charge: list of dicts (nothing saved)."""
    day = day or timezone.localdate()
    rules = list(LateFeeRule.objects.filter(is_active=True))
    if not rules:
        return []
    plans = {}
    out = []
    already = set(LateFeeCharge.objects.values_list('invoice_id', 'rule_id', 'due_date'))
    for inv in (Invoice.objects.filter(status__in=['issued', 'partial', 'overdue'])
                .select_related('student', 'term')):
        if inv.balance <= 0:
            continue
        plan = plans.setdefault(inv.term_id, list(FeeInstallment.objects.filter(term_id=inv.term_id).order_by('due_date')))
        for rule in rules:
            for inst, due, cum in _due_points(inv, plan):
                if (day - due).days <= rule.grace_days:
                    continue
                behind = cum - inv.amount_paid
                if behind <= 0 or (inv.id, rule.id, due) in already:
                    continue
                amount = rule.amount_for(behind)
                if amount <= 0:
                    continue
                out.append({'invoice': inv, 'rule': rule, 'installment': inst, 'due_date': due,
                            'behind': behind, 'amount': amount})
    return out


@transaction.atomic
def apply_late_fees(day=None):
    done = []
    for c in late_fee_candidates(day):
        inv = c['invoice']
        label = f"{c['rule'].name} · {c['installment'].label if c['installment'] else 'due ' + c['due_date'].strftime('%d %b %Y')}"
        line = InvoiceLine.objects.create(invoice=inv, description=label[:200], amount=c['amount'], quantity=1)
        LateFeeCharge.objects.create(invoice=inv, rule=c['rule'], installment=c['installment'],
                                     due_date=c['due_date'], line=line, amount=c['amount'])
        inv.recompute_totals()
        done.append(c)
    return done
