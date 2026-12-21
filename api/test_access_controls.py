"""Role-based access, least privilege and separation of duties (audit of 2026-12-20).

Each test names the control it protects. If one of these starts failing, a
person can again do on their own something that needs a second person, or
reach a module their role was not given.
"""
from datetime import date, timedelta
from decimal import Decimal as D

from django.utils import timezone

from accounts.models import CustomRole, RoleAccess, User
from api.tests import ApiTestBase
from billing.models import Payment
from exams.models import Exam, ExamPaper, ExamType, Score
from finance.models import Expense, ExpenseType, FinanceAccount, FinanceSettings, GLAccount
from hr.models import StaffProfile
from students.models import Student
from timetable.models import Subject, SubjectLoad


class AccessTestBase(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.boss = User.objects.create_user(email='boss@test.edu.gh', password='pass12345',
                                             full_name='Boss', role='superadmin', phone='0201112223')
        self.head = User.objects.create_user(email='head@test.edu.gh', password='pass12345',
                                             full_name='Head', role='head')
        self.bursar = User.objects.create_user(email='bursar@test.edu.gh', password='pass12345',
                                               full_name='Bursar', role='bursar')


class UserAdminTests(AccessTestBase):
    def test_only_super_admin_changes_accounts(self):
        # A head/administrator changing the Super Admin's phone could then sign in with an SMS code.
        for who in (self.admin, self.head):
            self.auth(who)
            r = self.client.patch(f'/api/v1/users/{self.boss.id}/', {'phone': '0559999999'}, format='json')
            self.assertIn(r.status_code, (403, 405))
            self.assertIn(self.client.delete(f'/api/v1/users/{self.boss.id}/').status_code, (403, 405))
            self.assertEqual(self.client.post('/api/v1/users/manage/', {
                'email': 'x@test.edu.gh', 'full_name': 'X', 'role': 'superadmin', 'password': 'Zz!long-pass-123'},
                format='json').status_code, 403)
            self.assertEqual(self.client.put('/api/v1/users/role-access/', {
                'role': 'admin', 'modules': ['users']}, format='json').status_code, 403)
        self.boss.refresh_from_db()
        self.assertEqual(self.boss.phone, '0201112223')
        self.assertTrue(User.objects.filter(pk=self.boss.pk).exists())


class ModuleGridTests(AccessTestBase):
    def test_taking_a_module_away_closes_its_api(self):
        clerk = CustomRole.objects.create(name='Fees clerk', base_role='bursar', modules=['billing'])
        u = User.objects.create_user(email='clerk@test.edu.gh', password='pass12345', full_name='Clerk',
                                     role='bursar', custom_role=clerk)
        self.auth(u)
        self.assertEqual(self.client.get('/api/v1/invoices/').status_code, 200)
        for url in ('/api/v1/finance/expenses/', '/api/v1/library-books/', '/api/v1/lessons/',
                    '/api/v1/dashboard/summary/', '/api/v1/analytics/overview/', '/api/v1/exports/builder/'):
            self.assertEqual(self.client.get(url).status_code, 403, url)

    def test_admin_type_roles_follow_the_grid_too(self):
        dash_only = CustomRole.objects.create(name='Front desk', base_role='admin', modules=['dashboard'])
        u = User.objects.create_user(email='desk@test.edu.gh', password='pass12345', full_name='Desk',
                                     role='admin', custom_role=dash_only)
        self.auth(u)
        for url in ('/api/v1/audit/', '/api/v1/students/', '/api/v1/enquiries/', '/api/v1/visitors/',
                    '/api/v1/integrations/', '/api/v1/system/status/', '/api/v1/users/'):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        self.assertEqual(self.client.post('/api/v1/students/', {}, format='json').status_code, 403)
        self.assertEqual(self.client.post('/api/v1/system/backups/', {}, format='json').status_code, 403)

    def test_head_and_admin_defaults(self):
        self.auth(self.head)
        self.assertEqual(self.client.get('/api/v1/audit/').status_code, 200)        # granted
        self.assertEqual(self.client.get('/api/v1/integrations/').status_code, 403)  # not granted
        self.auth(self.admin)
        self.assertEqual(self.client.get('/api/v1/audit/').status_code, 403)
        RoleAccess.objects.create(role='admin', modules=RoleAccess.modules_for('admin') + ['audit'])
        self.admin = User.objects.get(pk=self.admin.pk)
        self.auth(self.admin)
        self.assertEqual(self.client.get('/api/v1/audit/').status_code, 200)

    def test_portal_users_keep_the_assistant_but_not_staff_ai(self):
        self.auth(self.parent)
        self.assertEqual(self.client.get('/api/v1/ai/conversations/').status_code, 200)
        self.assertEqual(self.client.get('/api/v1/ai/lesson-plans/').status_code, 403)


class ExpenseDutiesTests(AccessTestBase):
    def setUp(self):
        super().setUp()
        s = FinanceSettings.get(); s.approval_threshold = D('500'); s.lock_date = None; s.save()
        self.et = ExpenseType.objects.create(name='Repairs')
        self.cash = FinanceAccount.objects.create(name='Cash box', kind='cash')
        self.bank = FinanceAccount.objects.create(name='Bank', kind='bank')

    def expense(self, user, amount, payee='Vendor A'):
        self.auth(user)
        return self.client.post('/api/v1/finance/expenses/', {
            'expense_type': self.et.id, 'amount': str(amount), 'date': str(timezone.localdate()),
            'paid_to': payee, 'method': 'cash', 'account': self.cash.id}, format='json')

    def test_nobody_approves_their_own_spending(self):
        r = self.expense(self.admin, 5000)
        self.assertEqual(r.data['status'], 'pending')              # admins' own big spends wait too
        eid = r.data['id']
        r = self.client.post(f'/api/v1/finance/expenses/{eid}/decision/', {'action': 'approve'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.auth(self.head)
        r = self.client.post(f'/api/v1/finance/expenses/{eid}/decision/', {'action': 'approve'}, format='json')
        self.assertEqual(r.status_code, 200)

    def test_approved_expense_cannot_be_redirected_or_deleted_by_bursar(self):
        eid = self.expense(self.bursar, 900).data['id']
        self.auth(self.head)
        self.client.post(f'/api/v1/finance/expenses/{eid}/decision/', {'action': 'approve'}, format='json')
        self.auth(self.bursar)
        r = self.client.patch(f'/api/v1/finance/expenses/{eid}/', {'paid_to': 'Someone else', 'account': self.bank.id},
                              format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Expense.all_objects.get(pk=eid).status, 'pending')
        e = Expense.all_objects.get(pk=eid); e.status = 'approved'; e.save()
        self.assertEqual(self.client.delete(f'/api/v1/finance/expenses/{eid}/').status_code, 403)

    def test_split_payments_to_one_payee_need_approval(self):
        statuses = [self.expense(self.bursar, 300).data['status'] for _ in range(2)]
        self.assertEqual(statuses, ['approved', 'pending'])        # 300 + 300 >= 500


class CashierDutiesTests(AccessTestBase):
    def pay(self, amount):
        self.auth(self.bursar)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': str(amount), 'method': 'cash',
                                                                          'notify': 'false'}, format='json')
        return r.data['payment']

    def test_issued_receipts_are_not_the_cashiers_to_change(self):
        pid = self.pay(300)
        r = self.client.patch(f'/api/v1/payments/{pid}/', {'amount': '30'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.client.patch(f'/api/v1/payments/{pid}/', {'received_by': self.admin.id}, format='json')
        self.assertEqual(Payment.objects.get(pk=pid).received_by, self.bursar)
        self.assertEqual(self.client.patch(f'/api/v1/payments/{pid}/', {'notes': 'typo fixed'}, format='json').status_code, 200)
        self.assertEqual(self.client.delete(f'/api/v1/payments/{pid}/').status_code, 403)
        r = self.client.post(f'/api/v1/payments/{pid}/refund/', {'amount': '50', 'reason': 'x', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f'/api/v1/payments/{pid}/refund/', {'amount': '50', 'reason': 'x', 'method': 'credit'}, format='json')
        self.assertEqual(r.status_code, 201)
        self.auth(self.admin)
        self.assertEqual(self.client.patch(f'/api/v1/payments/{pid}/', {'amount': '310'}, format='json').status_code, 200)

    def test_discounts_and_write_offs_need_the_head(self):
        self.auth(self.bursar)
        r = self.client.patch(f'/api/v1/invoices/{self.invoice.id}/', {'discount_amount': '1000'}, format='json')
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.discount_amount, D('0'))
        r = self.client.patch(f'/api/v1/invoices/{self.invoice.id}/', {'status': 'cancelled'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/v1/fee-discounts/', {'student': self.student.id, 'name': 'Waiver', 'kind': 'percent',
                                                        'value': '100'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get('/api/v1/fee-discounts/').status_code, 200)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/cancel/', {'reason': 'x'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_bursar_journals_cannot_move_cash_and_are_reversed_not_deleted(self):
        self.auth(self.bursar)
        self.client.get('/api/v1/finance/gl/accounts/')            # builds the chart
        cash = FinanceAccount.objects.create(name='Till', kind='cash')
        from finance.gl import finance_account_gl
        till = finance_account_gl(cash)
        expense = GLAccount.objects.get(system_key='general_expense')
        accrued = GLAccount.objects.get(system_key='payables')
        r = self.client.post('/api/v1/finance/gl/journals/', {'memo': 'hide shortage', 'lines': [
            {'account': expense.id, 'debit': '100'}, {'account': till.id, 'credit': '100'}]}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.post('/api/v1/finance/gl/journals/', {'memo': 'accrue repairs', 'lines': [
            {'account': expense.id, 'debit': '100'}, {'account': accrued.id, 'credit': '100'}]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.client.delete(f"/api/v1/finance/gl/journals/{r.data['id']}/").status_code, 403)
        self.assertEqual(self.client.post(f"/api/v1/finance/gl/journals/{r.data['id']}/reverse/", {},
                                          format='json').status_code, 201)


class ResultsDutiesTests(AccessTestBase):
    def setUp(self):
        super().setUp()
        self.subject = Subject.objects.create(name='Maths', code='MTH')
        SubjectLoad.objects.create(school_class=self.klass, subject=self.subject, teacher=self.teacher, periods_per_week=4)
        self.etype = ExamType.objects.create(name='End of term')
        self.exam = Exam.objects.create(name='T1', exam_type=self.etype, term=self.term, school_class=self.klass,
                                        start_date=date(2026, 12, 1), end_date=date(2026, 12, 5))
        self.paper = ExamPaper.objects.create(exam=self.exam, subject=self.subject)
        self.other_student = Student.objects.create(admission_no='NIS/2026/0009', full_name='Yaw B', gender='M',
                                                    school_class=self.klass_b)

    def test_teacher_enters_head_publishes_then_marks_freeze(self):
        self.auth(self.teacher)
        r = self.client.post(f'/api/v1/exam-papers/{self.paper.id}/scores/', {'scores': [
            {'student': self.student.id, 'raw_score': 60}, {'student': self.other_student.id, 'raw_score': 99}]},
            format='json')
        self.assertEqual(r.data['saved'], 1)                       # the other class's pupil is refused
        r = self.client.patch(f'/api/v1/exams/{self.exam.id}/', {'status': 'published'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'submit'}, format='json')
        self.auth(self.head)
        self.assertEqual(self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'approve'},
                                          format='json').status_code, 200)
        self.auth(self.teacher)
        sc = Score.objects.get(paper=self.paper, student=self.student)
        self.assertEqual(self.client.patch(f'/api/v1/scores/{sc.id}/', {'raw_score': '99'}, format='json').status_code, 400)
        self.assertEqual(self.client.post(f'/api/v1/exam-papers/{self.paper.id}/scores/', {'scores': [
            {'student': self.student.id, 'raw_score': 99}]}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(f'/api/v1/exams/{self.exam.id}/', {'status': 'marking'},
                                           format='json').status_code, 403)
        sc.refresh_from_db()
        self.assertEqual(sc.raw_score, D('60'))
        self.assertEqual(sc.graded_by, self.teacher)

    def test_teacher_cannot_self_publish_or_work_outside_their_classes(self):
        self.auth(self.teacher)
        base = {'name': 'Quiz', 'exam_type': self.etype.id, 'term': self.term.id,
                'start_date': '2026-12-01', 'end_date': '2026-12-02'}
        r = self.client.post('/api/v1/exams/', {**base, 'school_class': self.klass.id, 'status': 'published'}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.post('/api/v1/exams/', {**base, 'school_class': self.klass_b.id}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.post('/api/v1/scores/', {'paper': self.paper.id, 'student': self.other_student.id,
                                                 'raw_score': '50'}, format='json')
        self.assertEqual(r.status_code, 400)


class PayrollDutiesTests(AccessTestBase):
    def test_nobody_sets_their_own_pay(self):
        sp = StaffProfile.objects.create(user=self.admin, monthly_salary=D('2000'))
        self.auth(self.admin)
        r = self.client.patch(f'/api/v1/staff/{sp.id}/', {'monthly_salary': '9000'}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.patch(f'/api/v1/staff/{sp.id}/', {'bank_account': '000111'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.auth(self.head)
        r = self.client.patch(f'/api/v1/staff/{sp.id}/', {'monthly_salary': '2100'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        from accounts.models import AuditLog
        log = AuditLog.objects.filter(action='staff.pay_details').latest('created_at')
        self.assertEqual(D(log.details['monthly_salary'][1]), D('2100'))
