"""Cash-basis ledger: every shilling that came in or went out, per account.

Fee money is counted when it is received: fee payments (except those paid
from a student's credit, which was counted when the credit was deposited),
advance payments and overpayments, less refunds paid out. This module is the
one place that knows those rules, so the dashboard, reports, cash book and
statements always agree.
"""
from collections import defaultdict
from datetime import date as _date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.utils import timezone

Z = Decimal('0')


def _local_date(dt):
    return timezone.localtime(dt).date() if timezone.is_aware(dt) else dt.date()


# ------------------------------------------------------------------ lock date
def lock_date():
    from finance.models import FinanceSettings
    return FinanceSettings.get().lock_date


def check_open(*dates):
    """Raise ValidationError when any of `dates` falls in a closed period."""
    lock = lock_date()
    if not lock:
        return
    for d in dates:
        if d is None:
            continue
        if hasattr(d, 'hour'):
            d = _local_date(d)
        if d <= lock:
            raise ValidationError(f'The books are closed up to {lock:%d %b %Y}. '
                                  'Ask an administrator to reopen that period first.')


# ------------------------------------------------------------------ fee cash
def fee_cash_lines(d1=None, d2=None):
    """(date, label, amount, method) for fee money received or paid back."""
    from billing.models import Payment, Refund, CreditEntry
    out = []
    pays = Payment.objects.filter(status='completed').exclude(method='credit')
    refunds = Refund.objects.exclude(method='credit')
    credit = CreditEntry.objects.filter(kind__in=['deposit', 'overpayment', 'payout'])
    if d1:
        pays = pays.filter(paid_at__date__gte=d1); refunds = refunds.filter(refunded_at__date__gte=d1)
        credit = credit.filter(created_at__date__gte=d1)
    if d2:
        pays = pays.filter(paid_at__date__lte=d2); refunds = refunds.filter(refunded_at__date__lte=d2)
        credit = credit.filter(created_at__date__lte=d2)
    for p in pays.only('paid_at', 'amount', 'method'):
        out.append((_local_date(p.paid_at), 'School fees', p.amount, p.method))
    for c in credit.only('created_at', 'amount', 'method', 'kind'):
        out.append((_local_date(c.created_at), 'Fee refunds' if c.kind == 'payout' else 'Advance fee payments',
                    c.amount, c.method or 'cash'))
    for r in refunds.only('refunded_at', 'amount', 'method'):
        out.append((_local_date(r.refunded_at), 'Fee refunds', -r.amount, r.method))
    return out


def fee_cash_total(d1=None, d2=None):
    return sum((x[2] for x in fee_cash_lines(d1, d2)), Z)


# ------------------------------------------------------------------ accounts
class AccountMap:
    """Find the account an entry belongs to: its own, else by payment method."""

    def __init__(self):
        from finance.models import FinanceAccount
        self.accounts = list(FinanceAccount.objects.all())
        self.by_method = {}
        for a in self.accounts:
            if not a.is_active:
                continue
            for m in a.method_list:
                self.by_method.setdefault(m, a.id)

    def __call__(self, explicit_id, method):
        return explicit_id or self.by_method.get(method or 'cash')


def ledger(d2=None):
    """Every cash movement up to `d2`: dicts with account, date, description, amount (+in / -out)."""
    from billing.models import Payment, Refund, CreditEntry
    from finance.models import Income, Expense, CanteenCollection, Transfer
    amap = AccountMap()
    rows = []

    def add(acct, d, desc, amount, source, ref=''):
        rows.append({'account': acct, 'date': d, 'description': desc, 'amount': amount, 'source': source, 'ref': ref})

    inc = Income.objects.select_related('income_type')
    can = CanteenCollection.objects.select_related('school_class')
    exp = Expense.objects.select_related('expense_type', 'supplier')
    tr = Transfer.objects.select_related('from_account', 'to_account')
    pays = Payment.objects.filter(status='completed').exclude(method='credit').select_related('invoice__student')
    refunds = Refund.objects.exclude(method='credit').select_related('payment__invoice__student')
    credit = CreditEntry.objects.filter(kind__in=['deposit', 'overpayment', 'payout']).select_related('student')
    if d2:
        inc = inc.filter(date__lte=d2); can = can.filter(date__lte=d2); exp = exp.filter(date__lte=d2)
        tr = tr.filter(date__lte=d2); pays = pays.filter(paid_at__date__lte=d2)
        refunds = refunds.filter(refunded_at__date__lte=d2); credit = credit.filter(created_at__date__lte=d2)
    for e in inc:
        add(amap(e.account_id, e.method), e.date, f'{e.income_type.name}' + (f' · {e.received_from}' if e.received_from else ''),
            e.amount, 'income', e.reference)
    for c in can:
        add(amap(c.account_id, c.method), c.date, 'Canteen' + (f' · {c.school_class.name}' if c.school_class_id else ''),
            c.amount, 'canteen')
    for e in exp:
        who = e.supplier.name if e.supplier_id else e.paid_to
        add(amap(e.account_id, e.method), e.date, f'{e.expense_type.name}' + (f' · {who}' if who else ''),
            -e.amount, 'expense', e.reference)
    for p in pays:
        add(amap(None, p.method), _local_date(p.paid_at), f'Fees · {p.invoice.student.full_name}', p.amount,
            'fees', p.receipt_no)
    for c in credit:
        add(amap(None, c.method), _local_date(c.created_at),
            f'{c.get_kind_display()} · {c.student.full_name}', c.amount, 'credit', c.receipt_no or c.reference)
    for r in refunds:
        add(amap(None, r.method), _local_date(r.refunded_at),
            f'Refund · {r.payment.invoice.student.full_name}', -r.amount, 'refund', r.reference)
    for t in tr:
        add(t.from_account_id, t.date, f'Transfer to {t.to_account.name}', -t.amount, 'transfer', t.reference)
        add(t.to_account_id, t.date, f'Transfer from {t.from_account.name}', t.amount, 'transfer', t.reference)
    _asset_and_journal_rows(add, amap, d2)
    return rows, amap


def _asset_and_journal_rows(add, amap, d2):
    """Fixed assets bought or sold for cash, and manual journals that touch a money account."""
    from finance.models import FixedAsset, GLAccount, JournalLine
    bought = FixedAsset.objects.filter(funding='cash')
    sold = FixedAsset.objects.exclude(status='active').filter(disposal_proceeds__gt=0, disposal_date__isnull=False)
    if d2:
        bought = bought.filter(purchase_date__lte=d2); sold = sold.filter(disposal_date__lte=d2)
    for a in bought:
        add(amap(a.paid_from_id, a.method_paid), a.purchase_date, f'Asset bought · {a.tag} {a.name}', -a.cost,
            'asset', a.tag)
    for a in sold:
        add(amap(a.disposal_account_id, 'cash'), a.disposal_date, f'Asset sold · {a.tag} {a.name}',
            a.disposal_proceeds, 'asset', a.tag)
    gl_to_fa = {a.gl_account_id: a.id for a in amap.accounts if a.gl_account_id}
    unassigned = GLAccount.objects.filter(system_key='cash_unassigned').values_list('id', flat=True).first()
    ids = list(gl_to_fa) + ([unassigned] if unassigned else [])
    if not ids:
        return
    lines = JournalLine.objects.filter(entry__source='manual', account_id__in=ids).select_related('entry')
    if d2:
        lines = lines.filter(entry__date__lte=d2)
    for l in lines:
        add(gl_to_fa.get(l.account_id), l.entry.date, f'Journal · {l.entry.memo}', l.debit - l.credit, 'journal',
            l.entry.number)


def balances(d2=None):
    """{account_id: balance on d2}, plus the total of money not tied to any account under key None."""
    rows, amap = ledger(d2)
    out = defaultdict(lambda: Z)
    opening = {a.id: a for a in amap.accounts}
    for a in amap.accounts:
        if d2 is None or a.opening_date <= d2:
            out[a.id] += a.opening_balance
    for r in rows:
        a = opening.get(r['account'])
        if a and r['date'] < a.opening_date:
            continue
        out[r['account']] += r['amount']
    return dict(out)


def cash_book(account, d1=None, d2=None):
    rows, _ = ledger(d2)
    mine = sorted((r for r in rows if r['account'] == account.id and r['date'] >= account.opening_date),
                  key=lambda r: (r['date'], r['source']))
    bal = account.opening_balance
    lines = []
    for r in mine:
        if d1 and r['date'] < d1:
            bal += r['amount']
            continue
        bal += r['amount']
        lines.append({**r, 'money_in': r['amount'] if r['amount'] > 0 else Z,
                      'money_out': -r['amount'] if r['amount'] < 0 else Z, 'balance': bal})
    opening = bal - sum((l['amount'] for l in lines), Z)
    return {'opening': opening, 'closing': bal, 'lines': lines,
            'money_in': sum((l['money_in'] for l in lines), Z), 'money_out': sum((l['money_out'] for l in lines), Z)}


def month_start(d):
    return _date(d.year, d.month, 1)
