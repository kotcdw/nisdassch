"""Double-entry books (general ledger).

Every money record in NISDAS is posted here automatically as a balanced
journal (debits = credits):

  bill issued        Dr Fees receivable            Cr Fee income (per fee category)
  discount on bill   Dr Fee discounts              Cr Fees receivable
  late fee           Dr Fees receivable            Cr Late payment fees
  bill cancelled     the bill's posting reversed on the day it was cancelled
  fee payment        Dr Cash/bank account          Cr Fees receivable
  paid from credit   Dr Student credit (liability) Cr Fees receivable
  advance payment /  Dr Cash/bank account          Cr Student credit
    overpayment
  credit paid back   Dr Student credit             Cr Cash/bank account
  refund             Dr Fees receivable            Cr Cash/bank, or Student credit
  other income       Dr Cash/bank account          Cr Income type account
  canteen            Dr Cash/bank account          Cr Canteen income
  expense (approved) Dr Expense type account       Cr Cash/bank account
  transfer           Dr To account                 Cr From account
  opening balance    Dr Cash/bank account          Cr Opening balance equity
  payroll run        Dr Salaries + Employer SSNIT  Cr PAYE, SSNIT, Net salaries payable
  asset bought       Dr Fixed assets (category)    Cr Cash/bank, Payables, Equity or Donations
  depreciation       Dr Depreciation               Cr Accumulated depreciation
  asset disposed     Dr Cash + Acc. depreciation   Cr Fixed assets, +/- gain or loss

Postings are kept in step by signals (finance/signals.py). `rebuild()`
re-posts everything from the records, which is also done the first time the
ledger is opened. Manual journals made by the bursar are never touched.
"""
import logging
from collections import OrderedDict, defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone

from finance.ledger import AccountMap, _local_date

log = logging.getLogger(__name__)
Z = Decimal('0')
CENT = Decimal('0.01')

ASSET, LIAB, EQUITY, INCOME, EXPENSE = 'asset', 'liability', 'equity', 'income', 'expense'

# system key -> (code, name, type)
SYSTEM = OrderedDict([
    ('cash_unassigned', ('1090', 'Cash not assigned to an account', ASSET)),
    ('fees_receivable', ('1300', 'Fees receivable (debtors)', ASSET)),
    ('fixed_assets', ('1500', 'Fixed assets at cost', ASSET)),
    ('acc_depreciation', ('1590', 'Accumulated depreciation', ASSET)),
    ('payables', ('2000', 'Accounts payable (suppliers)', LIAB)),
    ('student_credit', ('2100', 'Fees paid in advance (student credit)', LIAB)),
    ('paye_payable', ('2200', 'PAYE payable (GRA)', LIAB)),
    ('ssnit_payable', ('2210', 'SSNIT payable', LIAB)),
    ('salaries_payable', ('2220', 'Net salaries payable', LIAB)),
    ('other_payroll', ('2230', 'Other payroll deductions payable', LIAB)),
    ('opening_equity', ('3000', 'Opening balance equity', EQUITY)),
    ('accumulated_fund', ('3100', 'Accumulated fund', EQUITY)),
    ('late_fee_income', ('4090', 'Late payment fees', INCOME)),
    ('fee_discounts', ('4095', 'Fee discounts and scholarships', INCOME)),
    ('canteen_income', ('4200', 'Canteen income', INCOME)),
    ('donations', ('4300', 'Donations and grants (assets)', INCOME)),
    ('other_income', ('4400', 'Other income', INCOME)),
    ('asset_gain', ('4900', 'Gain on sale of assets', INCOME)),
    ('salaries', ('5000', 'Salaries and wages', EXPENSE)),
    ('employer_ssnit', ('5010', 'Employer SSNIT contribution', EXPENSE)),
    ('general_expense', ('5100', 'General expenses', EXPENSE)),
    ('depreciation', ('5800', 'Depreciation', EXPENSE)),
    ('asset_loss', ('5900', 'Loss on disposal / write-off of assets', EXPENSE)),
    ('credit_adjustments', ('5950', 'Student credit adjustments', EXPENSE)),
])

# fee category -> code (income from bills)
FEE_CODES = {'tuition': '4000', 'exam': '4010', 'pta': '4020', 'ict': '4030', 'sports': '4040'}
FEE_OTHER_CODE_RANGE = (4050, 4089)
RANGES = {  # where automatically made accounts get their code
    'cash': (1001, 1049), 'bank': (1100, 1149), 'momo': (1200, 1249),
    'asset_category': (1501, 1589), 'income_type': (4401, 4499), 'expense_type': (5101, 5799),
}


# ------------------------------------------------------------------ accounts
def _free_code(lo, hi):
    from finance.models import GLAccount
    used = set(GLAccount.objects.filter(code__regex=r'^\d+$').values_list('code', flat=True))
    for n in range(lo, hi + 1):
        if str(n) not in used:
            return str(n)
    n = hi + 1
    while str(n) in used:
        n += 1
    return str(n)


def sys_account(key):
    """The system account for `key`, made on first use."""
    from finance.models import GLAccount
    acct = GLAccount.objects.filter(system_key=key).first()
    if acct:
        return acct
    code, name, typ = SYSTEM[key]
    if GLAccount.objects.filter(code=code).exists():
        code = _free_code(int(code), int(code) + 99)
    return GLAccount.objects.create(code=code, name=name, type=typ, system_key=key)


def ensure_chart():
    for key in SYSTEM:
        sys_account(key)


def fee_income_account(category, label=None):
    from finance.models import GLAccount
    key = f'fee_income:{category or "other"}'
    acct = GLAccount.objects.filter(system_key=key).first()
    if acct:
        return acct
    from billing.models import FEE_CATEGORY_CHOICES
    names = dict(FEE_CATEGORY_CHOICES)
    code = FEE_CODES.get(category)
    if not code or GLAccount.objects.filter(code=code).exists():
        code = _free_code(*FEE_OTHER_CODE_RANGE)
    name = f'Fee income: {names.get(category, label or "Other")}'
    return GLAccount.objects.create(code=code, name=name, type=INCOME, system_key=key)


def _linked(obj, rng_key, typ, name, key_prefix):
    from finance.models import GLAccount
    if obj.gl_account_id:
        return obj.gl_account
    key = f'{key_prefix}:{obj.pk}'
    acct = GLAccount.objects.filter(system_key=key).first()
    if not acct:
        acct = GLAccount.objects.create(code=_free_code(*RANGES[rng_key]), name=name[:120], type=typ, system_key=key)
    type(obj).objects.filter(pk=obj.pk).update(gl_account=acct)
    obj.gl_account = acct
    return acct


def finance_account_gl(fa):
    return _linked(fa, fa.kind if fa.kind in RANGES else 'cash', ASSET, fa.name, 'finance_account')


def income_type_gl(t):
    return _linked(t, 'income_type', INCOME, t.name, 'income_type')


def expense_type_gl(t):
    return _linked(t, 'expense_type', EXPENSE, t.name, 'expense_type')


def category_gl(c):
    return _linked(c, 'asset_category', ASSET, f'{c.name} at cost', 'asset_category')


class CashResolver:
    """Ledger account where money for (explicit account, method, date) sits."""

    def __init__(self):
        self.amap = AccountMap()
        self.by_id = {a.id: a for a in self.amap.accounts}

    def __call__(self, explicit_id, method, day):
        acct_id = self.amap(explicit_id, method)
        fa = self.by_id.get(acct_id)
        if not fa or (day and day < fa.opening_date):
            return sys_account('cash_unassigned')
        return finance_account_gl(fa)


_cash = None


def cash_for(explicit_id, method, day):
    return (_cash or CashResolver())(explicit_id, method, day)


# ------------------------------------------------------------------ posting
def post(source, source_id, kind, day, memo, lines, reference='', user=None):
    """Create or replace the journal for (source, source_id, kind).

    lines: iterable of (account, debit, credit, description, student_id). Lines
    with nothing on them are dropped; if nothing is left the journal is removed.
    """
    from finance.models import JournalEntry, JournalLine
    merged = []
    for acct, dr, cr, desc, student in lines:
        dr = Decimal(dr or 0).quantize(CENT); cr = Decimal(cr or 0).quantize(CENT)
        if dr < 0 or cr < 0:  # keep every amount positive
            dr, cr = max(dr, Z) + max(-cr, Z), max(cr, Z) + max(-dr, Z)
        net = dr - cr
        if net == 0:
            continue
        merged.append((acct, net if net > 0 else Z, -net if net < 0 else Z, desc, student))
    entry = JournalEntry.objects.filter(source=source, source_id=source_id, kind=kind).first()
    if not merged:
        if entry:
            entry.delete()
        return None
    total_dr = sum((m[1] for m in merged), Z); total_cr = sum((m[2] for m in merged), Z)
    if total_dr != total_cr:
        raise ValueError(f'Unbalanced posting for {source} {source_id}: Dr {total_dr} Cr {total_cr}')
    if entry:
        entry.date = day; entry.memo = memo[:240]; entry.reference = (reference or '')[:80]
        entry.save(update_fields=['date', 'memo', 'reference'])
        entry.lines.all().delete()
    else:
        entry = JournalEntry.objects.create(source=source, source_id=source_id, kind=kind, date=day,
                                            memo=memo[:240], reference=(reference or '')[:80], created_by=user)
        entry.number = f'JV-{entry.id:06d}'
        entry.save(update_fields=['number'])
    JournalLine.objects.bulk_create([
        JournalLine(entry=entry, account=a, debit=d, credit=c, description=(desc or '')[:240], student_id=s)
        for a, d, c, desc, s in merged])
    return entry


def unpost(source, source_id, kind=None):
    from finance.models import JournalEntry
    qs = JournalEntry.objects.filter(source=source, source_id=source_id)
    if kind:
        qs = qs.filter(kind=kind)
    qs.delete()


# ---- fees
def post_invoice(inv):
    from billing.models import LateFeeCharge
    if inv.status == 'draft':
        unpost('invoice', inv.id)
        return
    sid = inv.student_id
    who = inv.student.full_name
    fine_lines = set(LateFeeCharge.objects.filter(invoice=inv).values_list('line_id', flat=True))
    lines, gross = [], Z
    all_income = defaultdict(lambda: Z)
    for l in inv.lines.select_related('fee_item'):
        amt = l.amount * l.quantity
        if l.fee_item_id:
            acct = fee_income_account(l.fee_item.category)
        elif l.id in fine_lines:
            acct = sys_account('late_fee_income')
        else:
            acct = fee_income_account('other', 'Other')
        all_income[acct] += amt
        if l.id in fine_lines:
            continue  # posted on its own, on the day the fine was charged
        lines.append((acct, Z, amt, l.description, None))
        gross += amt
    recv = sys_account('fees_receivable')
    lines.append((recv, gross, Z, f'Bill {inv.number}', sid))
    if inv.discount_amount:
        lines.append((sys_account('fee_discounts'), inv.discount_amount, Z, 'Discounts', None))
        lines.append((recv, Z, inv.discount_amount, 'Discounts', sid))
    post('invoice', inv.id, 'main', inv.issue_date, f'Bill {inv.number} · {who}', lines, inv.number)
    if inv.status == 'cancelled':
        day = _local_date(inv.cancelled_at) if inv.cancelled_at else timezone.localdate()
        rev = [(a, amt, Z, 'Cancelled', None) for a, amt in all_income.items()]
        total = sum(all_income.values(), Z)
        rev.append((recv, Z, total - inv.discount_amount, 'Cancelled', sid))
        if inv.discount_amount:
            rev.append((sys_account('fee_discounts'), Z, inv.discount_amount, 'Cancelled', None))
        post('invoice', inv.id, 'cancel', day, f'Bill {inv.number} cancelled · {who}', rev, inv.number)
    else:
        unpost('invoice', inv.id, 'cancel')


def post_late_fee(charge):
    inv = charge.invoice
    if inv.status == 'draft':
        unpost('late_fee', charge.id)
        return
    post('late_fee', charge.id, 'main', _local_date(charge.created_at),
         f'Late fee on {inv.number} · {inv.student.full_name}',
         [(sys_account('fees_receivable'), charge.amount, Z, charge.rule.name if charge.rule_id else 'Late fee', inv.student_id),
          (sys_account('late_fee_income'), Z, charge.amount, '', None)], inv.number)


def post_payment(p):
    if p.status != 'completed':
        unpost('payment', p.id)
        return
    inv = p.invoice
    day = _local_date(p.paid_at)
    if p.method == 'credit':
        dr = sys_account('student_credit')
    else:
        dr = cash_for(None, p.method, day)
    post('payment', p.id, 'main', day, f'Fees received {p.receipt_no} · {inv.student.full_name}',
         [(dr, p.amount, Z, p.get_method_display(), inv.student_id if p.method == 'credit' else None),
          (sys_account('fees_receivable'), Z, p.amount, inv.number, inv.student_id)], p.receipt_no)


def post_refund(r):
    p = r.payment
    day = _local_date(r.refunded_at)
    cr = sys_account('student_credit') if r.method == 'credit' else cash_for(None, r.method, day)
    post('refund', r.id, 'main', day, f'Refund on {p.receipt_no} · {p.invoice.student.full_name}',
         [(sys_account('fees_receivable'), r.amount, Z, r.reason, p.invoice.student_id),
          (cr, Z, r.amount, r.get_method_display(), p.invoice.student_id if r.method == 'credit' else None)],
         r.reference)


def post_credit_entry(c):
    day = _local_date(c.created_at)
    credit = sys_account('student_credit')
    who = c.student.full_name
    if c.kind in ('deposit', 'overpayment', 'payout'):
        cash = cash_for(None, c.method or 'cash', day)
        lines = [(cash, c.amount, Z, c.get_kind_display(), None), (credit, Z, c.amount, '', c.student_id)]
    elif c.kind == 'adjustment':
        lines = [(sys_account('credit_adjustments'), c.amount, Z, c.note, None),
                 (credit, Z, c.amount, c.note, c.student_id)]
    else:  # refunds kept as credit and credit used on bills are posted from the refund / payment
        unpost('credit', c.id)
        return
    post('credit', c.id, 'main', day, f'{c.get_kind_display()} · {who}', lines, c.receipt_no or c.reference)


# ---- accounts module
def post_income(e):
    day = e.date
    post('income', e.id, 'main', day, f'{e.income_type.name}' + (f' · {e.received_from}' if e.received_from else ''),
         [(cash_for(e.account_id, e.method, day), e.amount, Z, e.description, None),
          (income_type_gl(e.income_type), Z, e.amount, e.description, None)], e.reference)


def post_canteen(c):
    day = c.date
    post('canteen', c.id, 'main', day, 'Canteen' + (f' · {c.school_class.name}' if c.school_class_id else ''),
         [(cash_for(c.account_id, c.method, day), c.amount, Z, c.notes, None),
          (sys_account('canteen_income'), Z, c.amount, c.notes, None)])


def post_expense(e):
    if e.status != 'approved':
        unpost('expense', e.id)
        return
    day = e.date
    who = e.supplier.name if e.supplier_id else e.paid_to
    post('expense', e.id, 'main', day, f'{e.expense_type.name}' + (f' · {who}' if who else ''),
         [(expense_type_gl(e.expense_type), e.amount, Z, e.description, None),
          (cash_for(e.account_id, e.method, day), Z, e.amount, e.description, None)], e.reference)


def post_transfer(t):
    post('transfer', t.id, 'main', t.date, f'Transfer {t.from_account.name} → {t.to_account.name}',
         [(finance_account_gl(t.to_account), t.amount, Z, t.note, None),
          (finance_account_gl(t.from_account), Z, t.amount, t.note, None)], t.reference)


def post_opening(fa):
    post('opening', fa.id, 'main', fa.opening_date, f'Opening balance · {fa.name}',
         [(finance_account_gl(fa), fa.opening_balance, Z, '', None),
          (sys_account('opening_equity'), Z, fa.opening_balance, '', None)])


def post_payroll(run):
    import calendar
    from datetime import date
    day = date(run.year, run.month, calendar.monthrange(run.year, run.month)[1])
    gross, ssnit, paye, net = run.total_gross, run.total_ssnit, run.total_paye, run.total_net
    employer = run.total_employer_ssnit
    other = gross - ssnit - paye - net
    lines = [(sys_account('salaries'), gross, Z, 'Gross pay', None),
             (sys_account('employer_ssnit'), employer, Z, 'Employer share', None),
             (sys_account('paye_payable'), Z, paye, 'PAYE', None),
             (sys_account('ssnit_payable'), Z, ssnit + employer, 'Employee + employer SSNIT', None)]
    if other >= 0:
        lines += [(sys_account('salaries_payable'), Z, net, 'Net pay', None),
                  (sys_account('other_payroll'), Z, other, 'Other deductions', None)]
    else:  # net shown higher than gross less deductions: pay what the slips say
        lines += [(sys_account('salaries_payable'), Z, net, 'Net pay', None),
                  (sys_account('other_payroll'), -other, Z, 'Allowances paid on top', None)]
    post('payroll', run.id, 'main', day, f'Payroll {day:%B %Y}', lines)


# ---- fixed assets
def post_asset(a):
    from finance.assets import accumulated
    cost_acct = category_gl(a.category)
    opening = a.opening_depreciation or Z
    lines = [(cost_acct, a.cost, Z, a.name, None)]
    if a.funding == 'cash':
        lines.append((cash_for(a.paid_from_id, a.method_paid, a.purchase_date), Z, a.cost, a.name, None))
    elif a.funding == 'payable':
        lines.append((sys_account('payables'), Z, a.cost, a.supplier.name if a.supplier_id else a.name, None))
    elif a.funding == 'donated':
        lines.append((sys_account('donations'), Z, a.cost, a.name, None))
    else:
        lines += [(sys_account('acc_depreciation'), Z, opening, 'Depreciation before joining the register', None),
                  (sys_account('opening_equity'), Z, a.cost - opening, a.name, None)]
    post('asset', a.id, 'main', a.purchase_date, f'Asset {a.tag} · {a.name}', lines, a.tag)
    if a.status in ('disposed', 'written_off') and a.disposal_date:
        acc = accumulated(a)
        proceeds = a.disposal_proceeds or Z
        book = a.cost - acc
        lines = [(sys_account('acc_depreciation'), acc, Z, '', None), (cost_acct, Z, a.cost, a.name, None)]
        if proceeds:
            lines.append((cash_for(a.disposal_account_id, 'cash', a.disposal_date), proceeds, Z, 'Sale proceeds', None))
        diff = proceeds - book
        if diff > 0:
            lines.append((sys_account('asset_gain'), Z, diff, '', None))
        elif diff < 0:
            lines.append((sys_account('asset_loss'), -diff, Z, '', None))
        post('asset', a.id, 'disposal', a.disposal_date,
             f'Asset {a.tag} {"sold" if a.status == "disposed" else "written off"} · {a.name}', lines, a.tag)
    else:
        unpost('asset', a.id, 'disposal')


def post_depreciation_run(run):
    by_cat = defaultdict(lambda: Z)
    for d in run.lines.select_related('asset__category'):
        by_cat[d.asset.category] += d.amount
    lines = []
    for cat, amt in by_cat.items():
        lines.append((sys_account('depreciation'), amt, Z, cat.name, None))
        lines.append((sys_account('acc_depreciation'), Z, amt, cat.name, None))
    post('depreciation', run.id, 'main', run.period, f'Depreciation for {run.period:%B %Y}', lines)


# ------------------------------------------------------------------ rebuild
@transaction.atomic
def rebuild():
    """Re-post every automatic journal from the records. Manual journals stay."""
    global _cash
    from billing.models import CreditEntry, Invoice, LateFeeCharge, Payment, Refund
    from finance.models import (CanteenCollection, DepreciationRun, Expense, FinanceAccount, FinanceSettings,
                                FixedAsset, Income, JournalEntry, Transfer)
    from hr.models import PayrollRun
    JournalEntry.objects.exclude(source='manual').delete()
    ensure_chart()
    _cash = CashResolver()
    try:
        for fa in FinanceAccount.objects.all():
            post_opening(fa)
        for inv in Invoice.objects.select_related('student'):
            post_invoice(inv)
        for c in LateFeeCharge.objects.select_related('invoice__student', 'rule'):
            post_late_fee(c)
        for p in Payment.objects.select_related('invoice__student'):
            post_payment(p)
        for r in Refund.objects.select_related('payment__invoice__student'):
            post_refund(r)
        for c in CreditEntry.objects.select_related('student'):
            post_credit_entry(c)
        for e in Income.objects.select_related('income_type'):
            post_income(e)
        for c in CanteenCollection.objects.select_related('school_class'):
            post_canteen(c)
        for e in Expense.all_objects.select_related('expense_type', 'supplier'):
            post_expense(e)
        for t in Transfer.objects.select_related('from_account', 'to_account'):
            post_transfer(t)
        for r in PayrollRun.objects.all():
            post_payroll(r)
        for a in FixedAsset.objects.select_related('category', 'supplier'):
            post_asset(a)
        for r in DepreciationRun.objects.all():
            post_depreciation_run(r)
    finally:
        _cash = None
    FinanceSettings.get()
    FinanceSettings.objects.filter(pk=1).update(gl_built_at=timezone.now())


def ensure_built():
    from finance.models import FinanceSettings
    if not FinanceSettings.get().gl_built_at:
        rebuild()


def mark_dirty():
    from finance.models import FinanceSettings
    FinanceSettings.objects.filter(pk=1).update(gl_built_at=None)


# ------------------------------------------------------------------ reports
def _sums(d1=None, d2=None):
    from finance.models import JournalLine
    qs = JournalLine.objects.all()
    if d1:
        qs = qs.filter(entry__date__gte=d1)
    if d2:
        qs = qs.filter(entry__date__lte=d2)
    return {r['account_id']: (r['dr'] or Z, r['cr'] or Z)
            for r in qs.values('account_id').annotate(dr=Sum('debit'), cr=Sum('credit'))}


def _natural(acct, dr, cr):
    """Balance on the account's normal side (debit for assets/expenses)."""
    return dr - cr if acct.debit_normal else cr - dr


def trial_balance(d2=None):
    from finance.models import GLAccount
    sums = _sums(None, d2)
    rows, tdr, tcr = [], Z, Z
    for a in GLAccount.objects.all():
        dr, cr = sums.get(a.id, (Z, Z))
        net = dr - cr
        if net == 0:
            continue
        row = {'id': a.id, 'code': a.code, 'name': a.name, 'type': a.type,
               'debit': net if net > 0 else Z, 'credit': -net if net < 0 else Z}
        tdr += row['debit']; tcr += row['credit']
        rows.append(row)
    return {'rows': rows, 'total_debit': tdr, 'total_credit': tcr, 'balanced': tdr == tcr}


def profit_and_loss(d1=None, d2=None):
    from finance.models import GLAccount
    sums = _sums(d1, d2)
    income, expenses = [], []
    for a in GLAccount.objects.filter(type__in=[INCOME, EXPENSE]):
        dr, cr = sums.get(a.id, (Z, Z))
        bal = _natural(a, dr, cr)
        if bal == 0:
            continue
        (income if a.type == INCOME else expenses).append({'id': a.id, 'code': a.code, 'name': a.name, 'amount': bal})
    ti = sum((r['amount'] for r in income), Z); te = sum((r['amount'] for r in expenses), Z)
    return {'income': income, 'expenses': expenses, 'total_income': ti, 'total_expenses': te, 'surplus': ti - te}


def balance_sheet(d2=None):
    from finance.models import GLAccount
    sums = _sums(None, d2)
    out = {ASSET: [], LIAB: [], EQUITY: []}
    surplus = Z
    for a in GLAccount.objects.all():
        dr, cr = sums.get(a.id, (Z, Z))
        bal = _natural(a, dr, cr)
        if a.type in (INCOME, EXPENSE):
            surplus += bal if a.type == INCOME else -bal
            continue
        if bal == 0:
            continue
        out[a.type].append({'id': a.id, 'code': a.code, 'name': a.name, 'amount': bal})
    ta = sum((r['amount'] for r in out[ASSET]), Z)
    tl = sum((r['amount'] for r in out[LIAB]), Z)
    te = sum((r['amount'] for r in out[EQUITY]), Z) + surplus
    return {'assets': out[ASSET], 'liabilities': out[LIAB], 'equity': out[EQUITY], 'surplus': surplus,
            'total_assets': ta, 'total_liabilities': tl, 'total_equity': te,
            'balanced': ta == tl + te}


def account_ledger(acct, d1=None, d2=None):
    from finance.models import JournalLine
    qs = JournalLine.objects.filter(account=acct).select_related('entry', 'student')
    opening = Z
    if d1:
        agg = qs.filter(entry__date__lt=d1).aggregate(dr=Sum('debit'), cr=Sum('credit'))
        opening = _natural(acct, agg['dr'] or Z, agg['cr'] or Z)
        qs = qs.filter(entry__date__gte=d1)
    if d2:
        qs = qs.filter(entry__date__lte=d2)
    bal = opening
    lines = []
    for l in qs.order_by('entry__date', 'entry_id', 'id'):
        bal += _natural(acct, l.debit, l.credit)
        lines.append({'date': l.entry.date, 'number': l.entry.number, 'entry': l.entry_id, 'memo': l.entry.memo,
                      'description': l.description, 'source': l.entry.source, 'reference': l.entry.reference,
                      'student': l.student.full_name if l.student_id else '',
                      'debit': l.debit, 'credit': l.credit, 'balance': bal})
    return {'opening': opening, 'closing': bal, 'lines': lines,
            'total_debit': sum((l['debit'] for l in lines), Z), 'total_credit': sum((l['credit'] for l in lines), Z)}


def check_against_records():
    """Compare ledger control accounts with the sub-ledgers they summarise."""
    from billing.models import CreditEntry, Invoice
    from finance.models import JournalLine
    recv = sys_account('fees_receivable'); credit = sys_account('student_credit')

    def bal(a):
        agg = JournalLine.objects.filter(account=a).aggregate(dr=Sum('debit'), cr=Sum('credit'))
        return _natural(a, agg['dr'] or Z, agg['cr'] or Z)

    invs = Invoice.objects.exclude(status__in=['draft', 'cancelled']).aggregate(
        t=Sum('total_amount'), d=Sum('discount_amount'), p=Sum('amount_paid'))
    debtors = (invs['t'] or Z) - (invs['d'] or Z) - (invs['p'] or Z)
    credits = CreditEntry.objects.aggregate(s=Sum('amount'))['s'] or Z
    from finance.ledger import balances
    from finance.models import FinanceAccount
    cash = balances()
    out = []
    for fa in FinanceAccount.objects.filter(gl_account__isnull=False).select_related('gl_account'):
        led, rec = bal(fa.gl_account), cash.get(fa.id, Z)
        out.append({'check': f'{fa.name}: ledger = cash book', 'ledger': led, 'records': rec, 'ok': led == rec})
    return out + [
        {'check': 'Fees receivable = unpaid bills', 'ledger': bal(recv), 'records': debtors, 'ok': bal(recv) == debtors},
        {'check': 'Student credit = credit held for students', 'ledger': bal(credit), 'records': credits,
         'ok': bal(credit) == credits},
    ]
