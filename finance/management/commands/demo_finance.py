"""Load (or remove) marked test data for following money through NISDAS.

    python manage.py demo_finance            add the test data
    python manage.py demo_finance --remove   take every test record out again

Every test record is marked so it can be found and removed:
  students   admission numbers DEMO-001 ... in classes "DEMO Basic 4" / "DEMO Basic 6"
  money      bank/cash accounts, types, supplier and asset category named "... (demo)" or "DEMO ..."
Guardian phone numbers start 000 and e-mails end @example.com, so no real
person can receive a text or e-mail from this data.

It does not run bulk billing, late fees or depreciation for the whole school:
only the test pupils are billed and fined, so real records are not touched.
"""
import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.test import Client
from django.test.utils import override_settings
from django.utils import timezone

D = Decimal
TAG = '(demo)'
MARKER = Path(settings.BASE_DIR) / 'backups' / 'demo-finance.json'

FAMILIES = [
    # (surname, [(first name, gender, birth year, class index)], how they are linked)
    ('Mensah', [('Kwame', 'M', 2013, 1), ('Akosua', 'F', 2015, 0), ('Kofi', 'M', 2016, 0)], 'phone'),
    ('Owusu', [('Abena', 'F', 2013, 1), ('Yaw', 'M', 2015, 0)], 'email'),
    ('Boateng', [('Efua', 'F', 2014, 1), ('Kojo', 'M', 2016, 0)], 'code'),
    ('Adjei', [('Ama', 'F', 2014, 1)], None),
    ('Asante', [('Kwabena', 'M', 2015, 0)], None),
    ('Darko', [('Esi', 'F', 2013, 1)], None),
    ('Nkrumah', [('Kwesi', 'M', 2016, 0)], None),
    ('Addo', [('Adwoa', 'F', 2014, 1)], None),
]


class Command(BaseCommand):
    help = 'Add (or with --remove, delete) marked finance test data.'

    def add_arguments(self, parser):
        parser.add_argument('--remove', action='store_true', help='Delete the test data again.')

    def handle(self, *args, **opts):
        if opts['remove']:
            self.remove()
        else:
            self.add()
        from finance import gl
        gl.mark_dirty()   # the ledger re-posts itself next time it is opened

    # ------------------------------------------------------------------ add
    def add(self):
        from students.models import Student
        if Student.objects.filter(admission_no__startswith='DEMO-').exists():
            raise CommandError('Test data is already loaded. Run with --remove first to start again.')
        from finance import ledger
        from schoolsettings.models import Term
        term = Term.objects.filter(is_current=True).first() or Term.objects.order_by('-start_date').first()
        if not term:
            raise CommandError('Create an academic year and a term first (Settings), then run this again.')
        today = timezone.localdate()
        start = max(term.start_date, today - timedelta(days=40))
        lock = ledger.lock_date()
        if lock and lock >= start:
            raise CommandError(f'The books are closed up to {lock}. Clear the period lock (Accounts → Period lock) first.')
        with override_settings(ALLOWED_HOSTS=['*'], SECURE_SSL_REDIRECT=False):
            with transaction.atomic():
                made = self._add(term, start, today)
        MARKER.parent.mkdir(parents=True, exist_ok=True)
        MARKER.write_text(json.dumps(made, indent=1))
        self.stdout.write(self.style.SUCCESS('Test data added:'))
        for k, v in made['summary'].items():
            self.stdout.write(f'  {k}: {v}')
        self.stdout.write('Remove it again with:  python manage.py demo_finance --remove')

    def _add(self, term, start, today):
        from accounts.models import User
        from billing.models import (FamilyLink, FeeDiscount, FeeItem, Invoice, InvoiceLine, LateFeeRule,
                                    SiblingDiscountRule, StudentFeeItem)
        from billing.services import apply_late_fees, bill_student, late_fee_candidates  # noqa: F401
        from billing.siblings import FamilyIndex
        from finance.models import (AssetCategory, Budget, CanteenCollection, Expense, ExpenseType, FinanceAccount,
                                    FixedAsset, Income, IncomeType, Reconciliation, Supplier, Transfer)
        from schoolsettings.models import Program, SchoolClass
        from students.models import Guardian, Student

        admin = (User.objects.filter(role='superadmin', is_active=True).first()
                 or User.objects.filter(role__in=['head', 'admin'], is_active=True).first())
        if not admin:
            raise CommandError('No active head or administrator account to record the test data with.')
        bursar = User.objects.filter(role='bursar', is_active=True).first()
        made = {'rules': {}, 'summary': {}}
        day = lambda n: start + timedelta(days=n)  # noqa: E731

        # ---- classes and fees (fees belong to the test classes only)
        program = Program.objects.filter(is_active=True).order_by('level').first() or \
            Program.objects.create(name='DEMO programme', code='DEMO')
        classes = [SchoolClass.objects.create(program=program, name=n) for n in ('DEMO Basic 4', 'DEMO Basic 6')]
        fees = {}
        for i, (c, tuition) in enumerate(zip(classes, (D('1200'), D('1400')))):
            fees[i] = [
                FeeItem.objects.create(name=f'Tuition {TAG}', category='tuition', amount=tuition, school_class=c),
                FeeItem.objects.create(name=f'PTA dues {TAG}', category='pta', amount=D('50'), school_class=c),
                FeeItem.objects.create(name=f'ICT levy {TAG}', category='ict', amount=D('80'), school_class=c),
            ]
        bus = [FeeItem.objects.create(name=f'School bus {TAG}', category='other', amount=D('300'), school_class=c,
                                      is_optional=True) for c in classes]

        # ---- pupils, guardians, families
        pupils, n = [], 0
        for surname, kids, link in FAMILIES:
            fam_no = len(pupils) + 101
            for first, gender, year, ci in kids:
                n += 1
                s = Student.objects.create(admission_no=f'DEMO-{n:03d}', full_name=f'{first} {surname}', gender=gender,
                                           school_class=classes[ci], date_of_birth=date(year, 3, n),
                                           notes='Test record from demo_finance')
                phone = f'000 555 {fam_no:03d}' if link != 'code' else f'000 556 {n:03d}'
                if link == 'phone' and kids.index((first, gender, year, ci)) == 1:
                    phone = f'+233 00 055 5{fam_no:03d}'   # same number written another way
                email = f'{surname.lower()}.family@example.com' if link == 'email' else f'{first.lower()}.{surname.lower()}@example.com'
                if link == 'email':
                    phone = f'000 557 {n:03d}'
                Guardian.objects.create(student=s, name=f'Mr/Mrs {surname}', relationship='guardian', phone=phone,
                                        email=email, is_primary=True)
                if link == 'code':
                    FamilyLink.objects.create(student=s, family_code='DEMO-BOATENG', note='Test record')
                pupils.append(s)
        by = {p.full_name: p for p in pupils}
        for name in ('Kwame Mensah', 'Abena Owusu', 'Esi Darko'):     # take the school bus
            StudentFeeItem.objects.create(student=by[name], fee_item=bus[1] if by[name].school_class == classes[1] else bus[0])
        FeeDiscount.objects.create(student=by['Ama Adjei'], term=term, name=f'Academic scholarship {TAG}',
                                   kind='percent', value=D('25'), reason='Test record', created_by=admin)

        if not SiblingDiscountRule.objects.exists():
            r2 = SiblingDiscountRule.objects.create(child_number=2, kind='percent', value=D('10'))
            r3 = SiblingDiscountRule.objects.create(child_number=3, kind='percent', value=D('15'), applies_to='tuition')
            made['rules']['sibling'] = [r2.id, r3.id]

        # ---- bills (test pupils only)
        idx = FamilyIndex()
        demo_items = fees[0] + fees[1] + bus   # never the school's real fee items
        invoices = {}
        for p in pupils:
            inv = bill_student(p, term, fee_items=demo_items, user=admin, family_index=idx)
            Invoice.objects.filter(pk=inv.pk).update(issue_date=day(0), due_date=day(14))
            inv.refresh_from_db()
            inv.recompute_totals()
            invoices[p.full_name] = inv

        # ---- money accounts (no payment methods, so real payments are not moved)
        cash = FinanceAccount.objects.create(name='DEMO Cash box', kind='cash', opening_balance=D('2000'), opening_date=day(0))
        bank = FinanceAccount.objects.create(name='DEMO GCB Bank', kind='bank', bank_name='GCB Bank',
                                             account_number='DEMO-0000', opening_balance=D('15000'), opening_date=day(0))

        # ---- fee payments through the real API (receipts, overpayment, refunds, credit)
        c = Client(raise_request_exception=True)
        c.force_login(admin)

        def call(url, data):
            r = c.post('/api/v1/' + url, data, content_type='application/json')
            if r.status_code >= 400:
                raise CommandError(f'{url} failed ({r.status_code}): {r.content[:300]!r}')
            return r.json() if r.content else {}

        def pay(name, amount, method, when, **extra):
            inv = invoices[name]
            res = call(f'invoices/{inv.id}/pay/', {'amount': str(amount), 'method': method, 'notify': 'false',
                                                   'reference': f'DEMO-{method.upper()}', **extra})
            from billing.models import Payment
            Payment.objects.filter(pk=res.get('payment')).update(paid_at=timezone.make_aware(
                datetime.combine(day(when), time(0)).replace(hour=10)))
            return res

        def balance(name):
            inv = invoices[name]; inv.refresh_from_db(); return inv.balance

        pay('Kwame Mensah', balance('Kwame Mensah'), 'cash', 2)                     # paid in full
        pay('Akosua Mensah', D('600'), 'momo', 3)                                   # part payment
        pay('Abena Owusu', balance('Abena Owusu') + D('250'), 'bank', 4, excess_to_credit=True)  # overpaid
        pay('Yaw Owusu', D('500'), 'momo', 5)
        pay('Efua Boateng', balance('Efua Boateng'), 'bank', 6)
        r = pay('Kwabena Asante', D('800'), 'cash', 7)
        call(f"payments/{r['payment']}/refund/", {'amount': '100', 'method': 'cash', 'reason': 'Charged twice (test)'})
        pay('Ama Adjei', D('400'), 'cash', 8)
        call(f"students/{by['Kwesi Nkrumah'].id}/credit/", {'kind': 'deposit', 'amount': '700', 'method': 'momo',
                                                           'reference': 'DEMO-ADV', 'note': 'Advance payment (test)'})
        # an extra bill raised by mistake, then cancelled
        extra = Invoice.objects.create(student=by['Adwoa Addo'], term=term, status='issued', due_date=day(20), created_by=admin)
        InvoiceLine.objects.create(invoice=extra, description=f'Uniform {TAG}', amount=D('150'))
        extra.recompute_totals()
        call(f'invoices/{extra.id}/cancel/', {'reason': 'Raised twice by mistake (test)'})

        # ---- late fees on the test bills only
        rule = LateFeeRule.objects.create(name=f'Late payment fee {TAG}', kind='fixed', value=D('50'), grace_days=0)
        if today > day(14):
            from billing.models import LateFeeCharge
            demo_ids = {i.id for i in invoices.values()}
            for cand in late_fee_candidates(today):
                if cand['invoice'].id in demo_ids and cand['rule'].id == rule.id:
                    inv = cand['invoice']
                    line = InvoiceLine.objects.create(invoice=inv, description=f'{rule.name} · due {cand["due_date"]:%d %b}',
                                                      amount=cand['amount'])
                    LateFeeCharge.objects.create(invoice=inv, rule=rule, installment=cand['installment'],
                                                 due_date=cand['due_date'], line=line, amount=cand['amount'])
                    inv.recompute_totals()
        rule.is_active = False   # so pressing "Apply late fees" later never fines real pupils with it
        rule.save()

        # ---- other income, expenses, canteen
        uni = IncomeType.objects.create(name=f'Uniform sales {TAG}')
        don = IncomeType.objects.create(name=f'Donations {TAG}')
        stat = ExpenseType.objects.create(name=f'Stationery {TAG}')
        rep = ExpenseType.objects.create(name=f'Repairs {TAG}')
        util = ExpenseType.objects.create(name=f'Utilities {TAG}')
        sup = Supplier.objects.create(name='DEMO Kumasi Stationers', phone='000 558 001', email='stationers@example.com')
        for d, t, amt, acct, who in ((3, uni, '450', cash, 'Parents'), (9, uni, '300', cash, 'Parents'),
                                     (12, don, '2000', bank, 'Old students association'), (20, uni, '180', cash, 'Parents')):
            Income.objects.create(income_type=t, amount=D(amt), date=day(d), received_from=who, method='cash',
                                  account=acct, term=term, reference='DEMO', recorded_by=admin)
        for d, t, amt, acct, extra_kw in ((4, stat, '650', bank, {'supplier': sup}), (10, rep, '380', cash, {'paid_to': 'Fitter'}),
                                          (15, util, '520', bank, {'paid_to': 'ECG prepaid'}), (22, stat, '240', cash, {'supplier': sup})):
            Expense.all_objects.create(expense_type=t, amount=D(amt), date=day(d), method='cash', account=acct, term=term,
                                       reference='DEMO', recorded_by=admin, status='approved', approved_by=admin, **extra_kw)
        Expense.all_objects.create(expense_type=rep, amount=D('1800'), date=day(25), method='cash', account=bank, term=term,
                                   reference='DEMO', paid_to='Roofing contractor', description='Roof repair (waiting for approval)',
                                   recorded_by=bursar or admin, status='pending')
        for d in range(1, 21, 3):
            for ci, cl in enumerate(classes):
                CanteenCollection.objects.create(date=day(d), school_class=cl, pupils=6 + ci, amount=D(str(30 + 5 * ci)),
                                                 method='cash', account=cash, term=term, notes='DEMO', recorded_by=admin)
        Transfer.objects.create(from_account=cash, to_account=bank, amount=D('1500'), date=day(16),
                                reference='DEMO', note='Cash banked (test)', recorded_by=admin)
        Budget.objects.create(expense_type=stat, term=term, amount=D('1000'), notes='Test budget')
        Budget.objects.create(expense_type=rep, term=term, amount=D('500'), notes='Test budget')

        # ---- a fixed asset bought from the bank
        cat = AssetCategory.objects.create(name=f'Computers {TAG}', method='straight_line', useful_life_years=D('4'))
        FixedAsset.objects.create(name='Staff room laptops x3 (test)', category=cat, cost=D('9600'), purchase_date=day(1),
                                  funding='cash', paid_from=bank, location='Staff room', custodian='Head teacher',
                                  supplier=sup, recorded_by=admin)

        from finance.ledger import balances
        bal = balances()
        Reconciliation.objects.create(account=bank, statement_date=today, statement_balance=bal.get(bank.id, D(0)) - D('15'),
                                      book_balance=bal.get(bank.id, D(0)), notes='Bank charges not yet recorded (test)',
                                      done_by=admin)
        made['summary'] = {
            'pupils': f'{len(pupils)} (DEMO-001 to DEMO-{len(pupils):03d}), 3 families of siblings',
            'bills': f'{len(invoices)} for {term} + 1 cancelled',
            'fee payments': '8 (cash, MoMo, bank), 1 overpayment kept as credit, 1 refund, 1 advance payment',
            'accounts': 'DEMO Cash box, DEMO GCB Bank (with a transfer and a reconciliation)',
            'income / expenses': '4 income, 4 approved expenses + 1 waiting for approval, canteen for 7 days',
            'other': 'supplier, 2 budgets, 1 fixed asset (laptops), late fees on unpaid test bills',
        }
        c.logout()   # drop the test login session
        return made

    # ------------------------------------------------------------------ remove
    def remove(self):
        from billing.models import FeeItem, Invoice, LateFeeRule, SiblingDiscountRule
        from finance.models import (AssetCategory, Budget, CanteenCollection, Expense, ExpenseType, FinanceAccount,
                                    FixedAsset, Income, IncomeType, Reconciliation, Supplier, Transfer)
        from schoolsettings.models import Program, SchoolClass
        from students.models import Student
        made = json.loads(MARKER.read_text()) if MARKER.exists() else {'rules': {}}
        with transaction.atomic():
            pupils = Student.objects.filter(admission_no__startswith='DEMO-')
            n_pupils = pupils.count()
            Invoice.objects.filter(student__in=pupils).delete()
            pupils.delete()
            accts = FinanceAccount.objects.filter(name__startswith='DEMO ')
            cats = AssetCategory.objects.filter(name__endswith=TAG)
            FixedAsset.objects.filter(category__in=cats).delete()
            cats.delete()
            itypes = IncomeType.objects.filter(name__endswith=TAG)
            etypes = ExpenseType.objects.filter(name__endswith=TAG)
            Income.objects.filter(income_type__in=itypes).delete()
            Expense.all_objects.filter(expense_type__in=etypes).delete()
            Budget.objects.filter(expense_type__in=etypes).delete()
            CanteenCollection.objects.filter(account__in=accts).delete()
            Transfer.objects.filter(from_account__in=accts).delete()
            Transfer.objects.filter(to_account__in=accts).delete()
            Reconciliation.objects.filter(account__in=accts).delete()
            for qs in (Income.objects.filter(account__in=accts), Expense.all_objects.filter(account__in=accts)):
                if qs.exists():
                    raise CommandError('Some real income or expenses were recorded in a DEMO account. '
                                       'Move them to a real account first, then run --remove again.')
            itypes.delete(); etypes.delete()
            Supplier.objects.filter(name__startswith='DEMO ').delete()
            gl_ids = list(accts.exclude(gl_account=None).values_list('gl_account_id', flat=True))
            accts.delete()
            FeeItem.objects.filter(name__endswith=TAG).delete()
            LateFeeRule.objects.filter(name__endswith=TAG).delete()
            classes = SchoolClass.objects.filter(name__startswith='DEMO ')
            classes.delete()
            Program.objects.filter(code='DEMO', classes__isnull=True).delete()
            SiblingDiscountRule.objects.filter(id__in=made.get('rules', {}).get('sibling', [])).delete()
            from finance.models import GLAccount, JournalEntry
            JournalEntry.objects.exclude(source='manual').delete()   # rebuilt from the records on next open
            GLAccount.objects.filter(id__in=gl_ids, lines__isnull=True).delete()
            GLAccount.objects.filter(system_key__regex=r'^(income_type|expense_type|asset_category|finance_account):',
                                     lines__isnull=True, name__contains=TAG).delete()
        if MARKER.exists():
            MARKER.unlink()
        self.stdout.write(self.style.SUCCESS(f'Test data removed ({n_pupils} test pupils and their money records).'))
