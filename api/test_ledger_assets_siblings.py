"""Tests for double-entry books, the fixed-asset register and the automatic sibling discount."""
from datetime import date
from decimal import Decimal

from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestBase
from billing.models import FeeItem, FamilyLink, Invoice, SiblingDiscountRule
from finance import gl
from finance.models import (
    ExpenseType, FinanceAccount, FinanceSettings, FixedAsset, IncomeType, JournalEntry, JournalLine,
)
from schoolsettings.models import Term
from students.models import Guardian, Student

D = Decimal


def tb_rows(client, **params):
    r = client.get('/api/v1/finance/gl/trial-balance/', params)
    return r, {row['code']: (D(str(row['debit'])), D(str(row['credit']))) for row in r.data['rows']}


class LedgerTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.bursar = User.objects.create_user(email='bursar@test.edu.gh', password='pass12345',
                                               full_name='Bursar', role='bursar')
        self.auth(self.admin)
        self.cash = self.client.post('/api/v1/finance/accounts/', {
            'name': 'Cash box', 'kind': 'cash', 'methods': 'cash', 'opening_balance': '100',
            'opening_date': '2026-01-01'}, format='json').data['id']
        self.bank = self.client.post('/api/v1/finance/accounts/', {
            'name': 'GCB', 'kind': 'bank', 'methods': 'bank,momo', 'opening_date': '2026-01-01'}, format='json').data['id']

    def test_everything_posts_balanced_and_matches_records(self):
        c = self.client
        # ledger is built on first open, then kept in step as records change
        r, rows = tb_rows(c)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data['balanced'])
        self.assertEqual(rows['1300'], (D('1000'), D('0')))           # the bill from setUp
        c.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '300', 'method': 'cash', 'notify': 'false'}, format='json')
        c.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '200', 'method': 'momo', 'notify': 'false'}, format='json')
        pay = self.invoice.payments.filter(method='cash').first()
        c.post(f'/api/v1/payments/{pay.id}/refund/', {'amount': '50', 'reason': 'Paid twice', 'method': 'cash'}, format='json')
        c.post(f'/api/v1/students/{self.student.id}/credit/', {'kind': 'deposit', 'amount': '600', 'method': 'cash'}, format='json')
        itype = IncomeType.objects.create(name='Uniform sales')
        etype = ExpenseType.objects.create(name='Repairs')
        c.post('/api/v1/finance/income/', {'income_type': itype.id, 'amount': '80', 'method': 'cash'}, format='json')
        c.post('/api/v1/finance/expenses/', {'expense_type': etype.id, 'amount': '40', 'method': 'bank'}, format='json')
        c.post('/api/v1/finance/canteen/', {'amount': '25', 'method': 'cash'}, format='json')
        c.post('/api/v1/finance/transfers/', {'from_account': self.cash, 'to_account': self.bank, 'amount': '100'}, format='json')
        r, rows = tb_rows(c)
        self.assertTrue(r.data['balanced'], r.data)
        for chk in r.data['checks']:
            self.assertTrue(chk['ok'], chk)
        self.invoice.refresh_from_db()
        recv = rows.get('1300', (D(0), D(0)))
        self.assertEqual(recv[0] - recv[1], self.invoice.balance)
        # income and expense type accounts were made automatically
        names = {a['name']: a for a in c.get('/api/v1/finance/gl/accounts/').data}
        self.assertIn('Uniform sales', names)
        self.assertEqual(D(names['Repairs']['balance']), D('40'))
        # a rebuild gives the same trial balance
        before = rows
        self.assertEqual(c.post('/api/v1/finance/gl/rebuild/').status_code, 200)
        _r, after = tb_rows(c)
        self.assertEqual(before, after)
        # balance sheet balances; P&L surplus = income - expenses
        bs = c.get('/api/v1/finance/gl/balance-sheet/').data
        self.assertTrue(bs['balanced'], bs)
        pl = c.get('/api/v1/finance/gl/profit-loss/').data
        self.assertEqual(D(str(pl['surplus'])), D('1000') + D('80') + D('25') - D('40'))
        for kind in ('trial-balance', 'balance-sheet', 'profit-loss'):
            self.assertEqual(c.get(f'/api/v1/finance/gl/{kind}/', {'file': 'pdf'}).status_code, 200)

    def test_cancelled_bill_and_deleted_payment_reverse(self):
        c = self.client
        tb_rows(c)
        c.post(f'/api/v1/invoices/{self.invoice.id}/cancel/', {'reason': 'Duplicate'}, format='json')
        r, rows = tb_rows(c)
        self.assertEqual(rows.get('1300', (D(0), D(0)))[0] - rows.get('1300', (D(0), D(0)))[1], D('0'))
        self.assertEqual(JournalEntry.objects.filter(source='invoice', source_id=self.invoice.id).count(), 2)
        p = c.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '10', 'method': 'cash', 'notify': 'false'}, format='json')
        self.assertEqual(p.status_code, 400)  # cancelled bills take no payments

    def test_manual_journal_rules_and_reverse(self):
        c = self.client
        tb_rows(c)
        accts = {a['code']: a['id'] for a in c.get('/api/v1/finance/gl/accounts/').data}
        bank_gl = FinanceAccount.objects.get(pk=self.bank).gl_account_id
        bad = c.post('/api/v1/finance/gl/journals/', {'memo': 'x', 'lines': [
            {'account': accts['5100'], 'debit': '10'}, {'account': bank_gl, 'credit': '9'}]}, format='json')
        self.assertEqual(bad.status_code, 400)
        self.assertIn('must be equal', bad.data['detail'])
        ok = c.post('/api/v1/finance/gl/journals/', {'memo': 'Bank charges', 'date': '2026-11-30', 'lines': [
            {'account': accts['5100'], 'debit': '15'}, {'account': bank_gl, 'credit': '15'}]}, format='json')
        self.assertEqual(ok.status_code, 201, ok.data)
        # the bank's cash book sees the journal, so ledger and cash book still agree
        book = c.get(f'/api/v1/finance/accounts/{self.bank}/book/').data
        self.assertEqual(D(str(book['closing'])), D('-15'))
        r, _rows = tb_rows(c)
        self.assertTrue(all(x['ok'] for x in r.data['checks']), r.data['checks'])
        # automatic journals cannot be deleted; manual ones can be reversed once
        auto = JournalEntry.objects.exclude(source='manual').first()
        self.assertEqual(c.delete(f'/api/v1/finance/gl/journals/{auto.id}/').status_code, 400)
        rev = c.post(f"/api/v1/finance/gl/journals/{ok.data['id']}/reverse/", {}, format='json')
        self.assertEqual(rev.status_code, 201, rev.data)
        self.assertEqual(c.post(f"/api/v1/finance/gl/journals/{ok.data['id']}/reverse/", {}, format='json').status_code, 400)
        # system accounts cannot be deleted; new ones can
        self.assertEqual(c.delete(f"/api/v1/finance/gl/accounts/{accts['1300']}/").status_code, 400)
        n = c.post('/api/v1/finance/gl/accounts/', {'code': '5160', 'name': 'Bank charges', 'type': 'expense'}, format='json')
        self.assertEqual(n.status_code, 201, n.data)
        led = c.get(f"/api/v1/finance/gl/accounts/{accts['5100']}/ledger/").data
        self.assertEqual(D(str(led['closing'])), D('0'))
        # lock date stops journals in closed periods
        FinanceSettings.objects.filter(pk=1).update(lock_date=date(2026, 11, 30))
        r = c.post('/api/v1/finance/gl/journals/', {'memo': 'Late', 'date': '2026-11-15', 'lines': [
            {'account': accts['5100'], 'debit': '1'}, {'account': bank_gl, 'credit': '1'}]}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_payroll_posts_to_liabilities(self):
        from hr.models import PayrollRun
        tb_rows(self.client)
        PayrollRun.objects.create(month=11, year=2026, total_gross=D('5000'), total_ssnit=D('275'),
                                  total_paye=D('400'), total_net=D('4325'), total_employer_ssnit=D('650'))
        r, rows = tb_rows(self.client)
        self.assertTrue(r.data['balanced'])
        self.assertEqual(rows['5000'], (D('5000'), D('0')))
        self.assertEqual(rows['2210'], (D('0'), D('925')))
        self.assertEqual(rows['2220'], (D('0'), D('4325')))

    def test_bursar_reads_and_posts_but_teacher_cannot(self):
        self.auth(self.bursar)
        self.assertEqual(self.client.get('/api/v1/finance/gl/trial-balance/').status_code, 200)
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/finance/gl/trial-balance/').status_code, 403)
        self.assertEqual(self.client.get('/api/v1/finance/assets/').status_code, 403)


class FixedAssetTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.auth(self.admin)
        self.bank = self.client.post('/api/v1/finance/accounts/', {
            'name': 'GCB', 'kind': 'bank', 'methods': 'bank', 'opening_balance': '20000',
            'opening_date': '2026-01-01'}, format='json').data['id']
        self.cat = self.client.post('/api/v1/finance/asset-categories/', {
            'name': 'Computers', 'method': 'straight_line', 'useful_life_years': '3'}, format='json').data['id']

    def add(self, **kw):
        data = {'name': 'Lab laptops', 'category': self.cat, 'cost': '3600', 'purchase_date': '2026-08-15',
                'funding': 'cash', 'paid_from': self.bank, 'location': 'ICT lab', **kw}
        return self.client.post('/api/v1/finance/assets/', data, format='json')

    def test_buy_depreciate_and_sell(self):
        c = self.client
        r = self.add()
        self.assertEqual(r.status_code, 201, r.data)
        aid = r.data['id']
        self.assertTrue(r.data['tag'].startswith('FA-'))
        # bank balance falls by the cost
        accts = {a['name']: D(str(a['balance'])) for a in c.get('/api/v1/finance/accounts/').data['accounts']}
        self.assertEqual(accts['GCB'], D('16400'))
        # nothing for August (month bought), 100/month after
        pv = c.get('/api/v1/finance/depreciation/', {'period': '2026-08'}).data
        self.assertEqual(pv['preview'], [])
        for m in ('2026-09', '2026-10'):
            rr = c.post('/api/v1/finance/depreciation/', {'period': m}, format='json')
            self.assertEqual(rr.status_code, 201, rr.data)
            self.assertEqual(D(rr.data['total']), D('100'))
        self.assertEqual(c.post('/api/v1/finance/depreciation/', {'period': '2026-10'}, format='json').status_code, 400)
        a = c.get(f'/api/v1/finance/assets/{aid}/').data
        self.assertEqual(D(a['book_value']), D('3400'))
        # financial details locked once depreciated
        self.assertEqual(c.patch(f'/api/v1/finance/assets/{aid}/', {'cost': '4000'}, format='json').status_code, 400)
        self.assertEqual(c.patch(f'/api/v1/finance/assets/{aid}/', {'location': 'Library'}, format='json').status_code, 200)
        self.assertEqual(c.delete(f'/api/v1/finance/assets/{aid}/').status_code, 400)
        # undo only the latest run
        runs = c.get('/api/v1/finance/depreciation/').data['runs']
        oldest = [x for x in runs if str(x['period']).startswith('2026-09')][0]
        self.assertEqual(c.delete(f"/api/v1/finance/depreciation/{oldest['id']}/").status_code, 400)
        # sell for 3000 -> loss of 400; book entries balance
        rr = c.post(f'/api/v1/finance/assets/{aid}/dispose/', {'date': '2026-11-10', 'proceeds': '3000',
                                                                'account': self.bank}, format='json')
        self.assertEqual(rr.status_code, 200, rr.data)
        r, rows = tb_rows(c)
        self.assertTrue(r.data['balanced'])
        self.assertTrue(all(x['ok'] for x in r.data['checks']), r.data['checks'])
        self.assertEqual(rows['5900'], (D('400'), D('0')))
        self.assertEqual(rows['5800'], (D('200'), D('0')))
        self.assertNotIn('1501', rows)   # cost and accumulated depreciation cleared
        self.assertEqual(c.get('/api/v1/finance/assets/', {'file': 'xlsx'}).status_code, 200)

    def test_existing_and_donated_assets_and_reducing_balance(self):
        c = self.client
        r = self.add(name='School bus', cost='120000', funding='existing', opening_depreciation='40000',
                     purchase_date='2022-01-10', paid_from=None)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(D(r.data['book_value']), D('80000'))
        bad = self.add(name='Desks', funding='payable', paid_from=None)
        self.assertEqual(bad.status_code, 400)   # payable needs a supplier
        cat2 = c.post('/api/v1/finance/asset-categories/', {'name': 'Vehicles', 'method': 'reducing_balance',
                                                            'rate_percent': '24'}, format='json').data['id']
        r2 = self.add(name='Pick-up', category=cat2, cost='60000', funding='donated', paid_from=None,
                      purchase_date='2026-09-01')
        self.assertEqual(r2.status_code, 201, r2.data)
        run = c.post('/api/v1/finance/depreciation/', {'period': '2026-10'}, format='json')
        self.assertEqual(run.status_code, 201, run.data)
        pickup = FixedAsset.objects.get(pk=r2.data['id'])
        self.assertEqual(pickup.depreciations.get().amount, D('1200.00'))  # 60000 x 24% / 12
        r, rows = tb_rows(c)
        self.assertTrue(r.data['balanced'])
        self.assertEqual(rows['4300'], (D('0'), D('60000')))   # donation counted as income


class SiblingDiscountTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.auth(self.admin)
        FeeItem.objects.create(name='Tuition', category='tuition', amount=D('1000'))
        FeeItem.objects.create(name='PTA', category='pta', amount=D('100'))
        self.t2 = Term.objects.create(academic_year=self.year, name='second', start_date=date(2027, 1, 5),
                                      end_date=date(2027, 4, 1))
        # Ama (setUp) is the eldest; Kofi shares her mother's number written another way
        self.student.date_of_birth = date(2012, 1, 1); self.student.save()
        self.kofi = Student.objects.create(admission_no='NIS/2026/0002', full_name='Kofi Mensah', gender='M',
                                           school_class=self.klass, date_of_birth=date(2014, 5, 1))
        Guardian.objects.create(student=self.kofi, name='Mum', phone='+233 24 400 0111')
        self.esi = Student.objects.create(admission_no='NIS/2026/0003', full_name='Esi Mensah', gender='F',
                                          school_class=self.klass_b, date_of_birth=date(2016, 2, 1))
        self.other = Student.objects.create(admission_no='NIS/2026/0004', full_name='Yaw Boateng', gender='M',
                                            school_class=self.klass)
        Guardian.objects.create(student=self.other, name='Dad', phone='0201112223')
        self.client.post('/api/v1/billing/sibling-rules/', {'child_number': 2, 'kind': 'percent', 'value': '10'}, format='json')
        self.client.post('/api/v1/billing/sibling-rules/', {'child_number': 3, 'kind': 'percent', 'value': '20',
                                                            'applies_to': 'tuition'}, format='json')

    def test_families_found_and_discount_applied_on_billing(self):
        c = self.client
        # Esi has no shared guardian: link her by family code
        r = c.post('/api/v1/billing/siblings/link/', {'student': self.esi.id, 'family_code': 'MENSAH'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        c.post('/api/v1/billing/siblings/link/', {'student': self.student.id, 'family_code': 'mensah'}, format='json')
        fams = c.get('/api/v1/billing/siblings/').data['families']
        self.assertEqual(len(fams), 1)
        self.assertEqual([m['name'] for m in fams[0]['members']], ['Ama Mensah', 'Kofi Mensah', 'Esi Mensah'])
        r = c.post('/api/v1/billing/bulk/', {'term': self.t2.id}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        get = lambda s: Invoice.objects.get(student=s, term=self.t2)  # noqa: E731
        self.assertEqual(get(self.student).sibling_discount, D('0'))
        self.assertEqual(get(self.kofi).sibling_discount, D('110.00'))   # 10% of 1100
        self.assertEqual(get(self.esi).sibling_discount, D('200.00'))    # 20% of tuition 1000
        self.assertEqual(get(self.other).sibling_discount, D('0'))
        self.assertEqual(get(self.esi).balance, D('900'))

    def test_highest_fee_order_exclude_and_reapply(self):
        c = self.client
        r = c.post('/api/v1/billing/bulk/', {'term': self.t2.id}, format='json')
        self.assertEqual(Invoice.objects.get(student=self.kofi, term=self.t2).sibling_discount, D('110.00'))
        # change the rule and re-apply to the term
        rule = SiblingDiscountRule.objects.get(child_number=2)
        c.patch(f'/api/v1/billing/sibling-rules/{rule.id}/', {'kind': 'fixed', 'value': '50'}, format='json')
        pv = c.get('/api/v1/billing/siblings/', {'term': self.t2.id}).data
        kofi = [m for f in pv['families'] for m in f['members'] if m['id'] == self.kofi.id][0]
        self.assertEqual(D(kofi['invoice']['would_be']), D('50'))
        r = c.post('/api/v1/billing/siblings/', {'term': self.t2.id}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['changed']), 1)
        self.assertEqual(Invoice.objects.get(student=self.kofi, term=self.t2).sibling_discount, D('50.00'))
        # excluded students are not siblings any more
        c.post('/api/v1/billing/siblings/link/', {'student': self.kofi.id, 'exclude': True}, format='json')
        self.assertEqual(c.get('/api/v1/billing/siblings/').data['families'], [])
        c.post('/api/v1/billing/siblings/', {'term': self.t2.id}, format='json')
        self.assertEqual(Invoice.objects.get(student=self.kofi, term=self.t2).sibling_discount, D('0'))

    def test_no_stack_takes_the_bigger_discount_and_rules_validated(self):
        c = self.client
        FinanceSettings.objects.update_or_create(pk=1, defaults={'sibling_stacks': False})
        c.post('/api/v1/fee-discounts/', {'student': self.kofi.id, 'name': 'Bursary', 'kind': 'fixed', 'value': '300'},
               format='json')
        c.post('/api/v1/billing/bulk/', {'term': self.t2.id}, format='json')
        inv = Invoice.objects.get(student=self.kofi, term=self.t2)
        self.assertEqual(inv.discount_amount, D('300.00'))
        self.assertEqual(inv.sibling_discount, D('0'))
        self.assertEqual(c.post('/api/v1/billing/sibling-rules/', {'child_number': 1, 'value': '5'}, format='json').status_code, 400)
        self.assertEqual(c.post('/api/v1/billing/sibling-rules/', {'child_number': 4, 'value': '150'}, format='json').status_code, 400)
        self.auth(User.objects.create_user(email='b@t.gh', password='pass12345', full_name='B', role='bursar'))
        self.assertEqual(c.get('/api/v1/billing/siblings/').status_code, 200)
        self.assertEqual(c.post('/api/v1/billing/sibling-rules/', {'child_number': 5, 'value': '5'}, format='json').status_code, 403)


class DepreciationOrderTests(FixedAssetTests):
    def test_months_in_order_and_catch_up(self):
        c = self.client
        self.add()   # bought 15 Aug 2026, 100 a month
        pv = c.get('/api/v1/finance/depreciation/', {'period': '2026-11'}).data
        self.assertEqual(len(pv['months_behind']), 2)          # September, October
        r = c.post('/api/v1/finance/depreciation/', {'period': '2026-11', 'catch_up': True}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual((r.data['months'], D(r.data['total'])), (3, D('300')))
        # an earlier month cannot be charged after a later one
        FixedAsset.objects.create(name='Old desk', category_id=self.cat, cost=D('1200'), purchase_date=date(2026, 1, 5),
                                  funding='donated')
        self.assertEqual(c.post('/api/v1/finance/depreciation/', {'period': '2026-10'}, format='json').status_code, 400)
