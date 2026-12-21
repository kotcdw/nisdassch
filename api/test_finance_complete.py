"""Tests for the finance-module completion: instalments, late fees, optional fees,
refunds, credit, receipts, collections, accounts, budgets, approvals, statement, lock."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from accounts.models import User
from api.tests import ApiTestBase
from billing.models import (
    CreditEntry, FeeInstallment, FeeItem, Invoice, LateFeeRule, Payment, StudentFeeItem, student_credit,
)
from finance.models import Expense, ExpenseType, FinanceAccount, FinanceSettings
from students.models import Student

D = Decimal


class FeesCompletionTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.bursar = User.objects.create_user(email='bursar@test.edu.gh', password='pass12345',
                                               full_name='Bursar', role='bursar')
        self.auth(self.bursar)

    def pay(self, inv, amount, **extra):
        return self.client.post(f'/api/v1/invoices/{inv.id}/pay/', {'amount': str(amount), 'method': 'cash',
                                                                    'notify': 'false', **extra}, format='json')

    def test_receipt_numbers_and_receipt_pdf(self):
        r1 = self.pay(self.invoice, 100); r2 = self.pay(self.invoice, 50)
        self.assertEqual(r1.status_code, 201, r1.data)
        n1 = int(r1.data['receipt_no'].split('-')[1]); n2 = int(r2.data['receipt_no'].split('-')[1])
        self.assertEqual(n2, n1 + 1)
        pdf = self.client.get(f"/api/v1/payments/{r1.data['payment']}/receipt/")
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b'%PDF'))

    def test_overpayment_goes_to_credit_and_is_used_on_next_bill(self):
        r = self.pay(self.invoice, 1200)
        self.assertEqual(r.status_code, 400)                      # refused without the tick
        r = self.pay(self.invoice, 1200, excess_to_credit=True)
        self.assertEqual(r.status_code, 201, r.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'paid')
        self.assertEqual(student_credit(self.student.id), D('200'))
        # next term's bulk bill uses the credit
        from schoolsettings.models import Term
        t2 = Term.objects.create(academic_year=self.year, name='second', start_date=date(2027, 1, 5), end_date=date(2027, 4, 1))
        FeeItem.objects.create(name='Tuition', amount=D('500'))
        r = self.client.post('/api/v1/billing/bulk/', {'term': t2.id}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        inv2 = Invoice.objects.get(student=self.student, term=t2)
        self.assertEqual(inv2.amount_paid, D('200'))
        self.assertEqual(inv2.balance, D('300'))
        self.assertEqual(student_credit(self.student.id), D('0'))
        # credit-paid money is not counted twice as income
        s = self.client.get('/api/v1/finance/statement/').data
        fees = sum(D(str(x['amount'])) for x in s['income'] if x['name'] in ('School fees', 'Advance fee payments'))
        self.assertEqual(fees, D('1200'))

    def test_advance_deposit_pays_open_bills(self):
        r = self.client.post(f'/api/v1/students/{self.student.id}/credit/', {'kind': 'deposit', 'amount': '300', 'method': 'momo'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, D('300'))
        self.assertEqual(D(str(r.data['balance'])), D('0'))
        # paying credit out in cash is for the head/administrator, not the cashier
        r = self.client.post(f'/api/v1/students/{self.student.id}/credit/', {'kind': 'payout', 'amount': '10', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 403)
        # payout more than the credit is refused
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/students/{self.student.id}/credit/', {'kind': 'payout', 'amount': '10', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_refund_cash_and_to_credit(self):
        p = self.pay(self.invoice, 400).data['payment']
        r = self.client.post(f'/api/v1/payments/{p}/refund/', {'amount': '500', 'reason': 'x'}, format='json')
        self.assertEqual(r.status_code, 400)                      # more than paid
        r = self.client.post(f'/api/v1/payments/{p}/refund/', {'amount': '100'}, format='json')
        self.assertEqual(r.status_code, 400)                      # no reason
        r = self.client.post(f'/api/v1/payments/{p}/refund/', {'amount': '100', 'reason': 'Paid twice', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 403)                      # cashier cannot pay money back out
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/payments/{p}/refund/', {'amount': '100', 'reason': 'Paid twice', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.auth(self.bursar)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, D('300'))
        r = self.client.post(f'/api/v1/payments/{p}/refund/', {'amount': '50', 'reason': 'Left school', 'method': 'credit'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.assertEqual(student_credit(self.student.id), D('50'))
        self.assertEqual(self.client.delete(f'/api/v1/payments/{p}/').status_code, 403)  # issued receipt: not the cashier's to delete
        self.auth(self.admin)
        self.assertEqual(self.client.delete(f'/api/v1/payments/{p}/').status_code, 400)  # has refunds
        self.auth(self.bursar)
        st = self.client.get(f'/api/v1/students/{self.student.id}/statement/').data
        self.assertEqual(D(str(st['paid'])), D('250'))
        col = self.client.get('/api/v1/billing/collections/').data
        self.assertEqual(D(str(col['cash_total'])), D('300'))     # 400 in, 100 cash refund out

    def test_cancel_invoice_needs_reason_and_no_payments(self):
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/cancel/', {'reason': 'Billed twice'}, format='json')
        self.assertEqual(r.status_code, 403)                      # write-offs need the head/administrator
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/cancel/', {}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/cancel/', {'reason': 'Billed twice'}, format='json')
        self.assertEqual(r.status_code, 200)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.status, 'cancelled')
        self.invoice.recompute_totals()
        self.assertEqual(self.invoice.status, 'cancelled')
        self.assertEqual(self.pay(self.invoice, 10).status_code, 400)

    def test_optional_fee_only_billed_to_opted_in(self):
        other = Student.objects.create(admission_no='NIS/2026/0002', full_name='Kofi Boateng', gender='M', school_class=self.klass)
        FeeItem.objects.create(name='Tuition', amount=D('500'))
        bus = FeeItem.objects.create(name='School bus', category='transport', amount=D('200'), is_optional=True)
        r = self.client.post('/api/v1/student-fee-items/', {'student': self.student.id, 'fee_item': bus.id}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        tuition = FeeItem.objects.get(name='Tuition')
        r = self.client.post('/api/v1/student-fee-items/', {'student': other.id, 'fee_item': tuition.id}, format='json')
        self.assertEqual(r.status_code, 400)                      # not optional
        self.invoice.delete()
        self.client.post('/api/v1/billing/bulk/', {}, format='json')
        self.assertEqual(Invoice.objects.get(student=self.student).total_amount, D('700'))
        self.assertEqual(Invoice.objects.get(student=other).total_amount, D('500'))

    def test_instalments_due_now_and_late_fees_once(self):
        today = timezone.localdate()
        FeeInstallment.objects.create(term=self.term, label='First half', due_date=today - timedelta(days=20), percent=D('50'))
        FeeInstallment.objects.create(term=self.term, label='Second half', due_date=today + timedelta(days=20), percent=D('50'))
        r = self.client.post('/api/v1/fee-installments/', {'term': self.term.id, 'label': 'Extra', 'due_date': today.isoformat(), 'percent': '10'}, format='json')
        self.assertEqual(r.status_code, 400)                      # would pass 100%
        inv = self.client.get(f'/api/v1/invoices/{self.invoice.id}/').data
        self.assertEqual(inv['due_now'], 500.0)
        self.assertEqual(inv['overdue_amount'], 500.0)
        LateFeeRule.objects.create(name='Late fee', kind='fixed', value=D('20'), grace_days=7)
        prev = self.client.get('/api/v1/billing/late-fees/').data
        self.assertEqual(prev['count'], 1)
        r = self.client.post('/api/v1/billing/late-fees/', {}, format='json')
        self.assertEqual(r.data['charged'], 1)
        self.assertEqual(self.client.post('/api/v1/billing/late-fees/', {}, format='json').data['charged'], 0)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.total_amount, D('1020'))

    def test_debtors_ageing(self):
        d = self.client.get('/api/v1/billing/debtors/').data
        self.assertIn('ageing', d)
        self.assertEqual(sum(D(str(v)) for v in d['ageing'].values()), D(str(d['total'])))
        x = self.client.get('/api/v1/billing/debtors/', {'file': 'xlsx', 'ageing': 1})
        self.assertEqual(x.status_code, 200)

    def test_collections_report_groups_and_exports(self):
        self.pay(self.invoice, 100)
        r = self.client.get('/api/v1/billing/collections/', {'group': 'cashier'})
        self.assertEqual(r.data['groups'][0]['label'], 'Bursar')
        self.assertEqual(self.client.get('/api/v1/billing/collections/', {'file': 'pdf'}).status_code, 200)
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/billing/collections/').status_code, 403)


class AccountsCompletionTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.bursar = User.objects.create_user(email='bursar@test.edu.gh', password='pass12345',
                                               full_name='Bursar', role='bursar')
        self.etype = ExpenseType.objects.create(name='Repairs')

    def test_accounts_cash_book_transfers_and_reconciliation(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/finance/accounts/', {'name': 'Cash box', 'kind': 'cash', 'methods': 'cash',
                                                          'opening_balance': '100', 'opening_date': '2026-01-01'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        cash = r.data['id']
        bank = self.client.post('/api/v1/finance/accounts/', {'name': 'GCB', 'kind': 'bank', 'methods': 'bank,momo',
                                                             'opening_date': '2026-01-01'}, format='json').data['id']
        self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '300', 'method': 'cash', 'notify': 'false'}, format='json')
        self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '50', 'method': 'cash'}, format='json')
        r = self.client.post('/api/v1/finance/transfers/', {'from_account': cash, 'to_account': bank, 'amount': '200'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        accts = {a['name']: D(str(a['balance'])) for a in self.client.get('/api/v1/finance/accounts/').data['accounts']}
        self.assertEqual(accts, {'Cash box': D('150'), 'GCB': D('200')})
        book = self.client.get(f'/api/v1/finance/accounts/{cash}/book/').data
        self.assertEqual(D(str(book['closing'])), D('150'))
        self.assertEqual(len(book['lines']), 3)
        rec = self.client.post('/api/v1/finance/reconciliations/', {'account': bank, 'statement_date': timezone.localdate().isoformat(),
                                                                   'statement_balance': '190'}, format='json')
        self.assertEqual(rec.status_code, 201, rec.data)
        self.assertEqual(D(str(rec.data['difference'])), D('-10'))
        self.auth(self.bursar)   # bursar can read but not create accounts
        self.assertEqual(self.client.post('/api/v1/finance/accounts/', {'name': 'X'}, format='json').status_code, 403)

    def test_expense_approval_threshold(self):
        s = FinanceSettings.get(); s.approval_threshold = D('1000'); s.save()
        self.auth(self.bursar)
        small = self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '200'}, format='json')
        big = self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '5000'}, format='json')
        self.assertEqual(small.data['status'], 'approved')
        self.assertEqual(big.data['status'], 'pending')
        summ = self.client.get('/api/v1/finance/summary/').data
        self.assertEqual(D(str(summ['periods'][0]['expenses'])), D('200'))   # pending not counted
        self.assertEqual(self.client.post(f"/api/v1/finance/expenses/{big.data['id']}/decision/", {'action': 'approve'}, format='json').status_code, 403)
        self.auth(self.admin)
        r = self.client.post(f"/api/v1/finance/expenses/{big.data['id']}/decision/", {'action': 'reject'}, format='json')
        self.assertEqual(r.status_code, 400)                      # reason needed
        r = self.client.post(f"/api/v1/finance/expenses/{big.data['id']}/decision/", {'action': 'approve'}, format='json')
        self.assertEqual(r.data['status'], 'approved')
        self.assertEqual(Expense.objects.count(), 2)

    def test_expense_receipt_upload_is_checked(self):
        self.auth(self.bursar)
        e = self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '20'}, format='json').data['id']
        bad = SimpleUploadedFile('r.pdf', b'<script>alert(1)</script>', content_type='application/pdf')
        self.assertEqual(self.client.post(f'/api/v1/finance/expenses/{e}/receipt/', {'file': bad}, format='multipart').status_code, 400)
        exe = SimpleUploadedFile('r.exe', b'MZ...', content_type='application/octet-stream')
        self.assertEqual(self.client.post(f'/api/v1/finance/expenses/{e}/receipt/', {'file': exe}, format='multipart').status_code, 400)
        ok = SimpleUploadedFile('r.pdf', b'%PDF-1.4 test', content_type='application/pdf')
        self.assertEqual(self.client.post(f'/api/v1/finance/expenses/{e}/receipt/', {'file': ok}, format='multipart').status_code, 200)
        g = self.client.get(f'/api/v1/finance/expenses/{e}/receipt/')
        self.assertEqual(g.status_code, 200)
        self.assertEqual(g['Content-Type'], 'application/pdf')
        self.client.delete(f'/api/v1/finance/expenses/{e}/receipt/')
        self.auth(self.teacher)
        self.assertEqual(self.client.get(f'/api/v1/finance/expenses/{e}/receipt/').status_code, 403)

    def test_suppliers_and_budget_vs_actual(self):
        self.auth(self.admin)
        sup = self.client.post('/api/v1/finance/suppliers/', {'name': 'Kofi Carpentry', 'phone': '0244111222'}, format='json').data['id']
        self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '700', 'supplier': sup}, format='json')
        self.assertEqual(Expense.objects.get().paid_to, 'Kofi Carpentry')
        r = self.client.post('/api/v1/finance/budgets/', {'expense_type': self.etype.id, 'term': self.term.id, 'amount': '500'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        dup = self.client.post('/api/v1/finance/budgets/', {'expense_type': self.etype.id, 'term': self.term.id, 'amount': '1'}, format='json')
        self.assertEqual(dup.status_code, 400)
        rep = self.client.get('/api/v1/finance/budget-report/', {'term': self.term.id}).data
        self.assertTrue(rep['rows'][0]['over'])
        self.assertEqual(D(str(rep['rows'][0]['remaining'])), D('-200'))
        sups = self.client.get('/api/v1/finance/suppliers/').data
        self.assertEqual(D(str(sups[0]['total_paid'])), D('700'))
        self.assertEqual(self.client.delete(f'/api/v1/finance/suppliers/{sup}/').status_code, 400)

    def test_statement_and_lock_date(self):
        self.auth(self.admin)
        self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '400', 'method': 'cash', 'notify': 'false'}, format='json')
        self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '150', 'date': '2026-11-02'}, format='json')
        st = self.client.get('/api/v1/finance/statement/', {'term': self.term.id}).data
        self.assertEqual(D(str(st['surplus'])), D('250'))
        self.assertEqual(self.client.get('/api/v1/finance/statement/', {'file': 'pdf'}).status_code, 200)
        self.auth(self.bursar)
        self.assertEqual(self.client.patch('/api/v1/finance/settings/', {'lock_date': '2026-11-30'}, format='json').status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.patch('/api/v1/finance/settings/', {'lock_date': '2026-11-30'}, format='json').status_code, 200)
        e = Expense.objects.get()
        r = self.client.patch(f'/api/v1/finance/expenses/{e.id}/', {'amount': '1'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('closed', str(r.data))
        r = self.client.post('/api/v1/finance/expenses/', {'expense_type': self.etype.id, 'amount': '5', 'date': '2026-11-10'}, format='json')
        self.assertEqual(r.status_code, 400)
