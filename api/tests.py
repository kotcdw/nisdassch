from datetime import date, time
from decimal import Decimal
from unittest.mock import patch

import hashlib
import hmac
import json
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from accounts.models import AuditLog, User
from api.models import BackgroundJob
from api.jobs import enqueue, process_queued
from attendance.models import Record as AttendanceRecord, Session as AttendanceSession
from billing.models import FeeDiscount, Invoice, InvoiceLine, MomoTransaction, Payment, apply_discounts_to_invoice
from exams.models import Exam, ExamPaper, ExamType, Score
from homework.models import Assignment, Quiz, Submission
from hr.models import Payslip, StaffProfile
from messaging.models import EmailLog, SmsMessage
from operations.models import BoardingHouse, InventoryItem, LibraryBook, StockMovement, TransportRoute
from schoolsettings.models import AcademicYear, Program, SchoolClass, Term
from students.models import Guardian, Student
from timetable.models import Period, Subject


class ApiTestBase(TestCase):
    def setUp(self):
        self.year = AcademicYear.objects.create(
            name='2026/2027', start_date=date(2026, 9, 1), end_date=date(2027, 7, 31), is_current=True)
        self.term = Term.objects.create(
            academic_year=self.year, name='first', start_date=date(2026, 9, 1),
            end_date=date(2026, 12, 20), is_current=True)
        self.program = Program.objects.create(name='JHS', code='JHS', level=1)
        self.klass = SchoolClass.objects.create(program=self.program, name='JHS 1A')
        self.klass_b = SchoolClass.objects.create(program=self.program, name='JHS 1B')
        self.admin = User.objects.create_user(
            email='admin@test.edu.gh', password='pass12345', full_name='Admin User', role='admin')
        self.teacher = User.objects.create_user(
            email='teacher@test.edu.gh', password='pass12345', full_name='Teacher One', role='teacher')
        self.parent = User.objects.create_user(
            email='parent@test.edu.gh', password='pass12345', full_name='Parent User',
            role='parent', phone='0244000111')
        self.outsider = User.objects.create_user(
            email='other@test.edu.gh', password='pass12345', full_name='Other Parent', role='parent')
        self.student = Student.objects.create(
            admission_no='NIS/2026/0001', full_name='Ama Mensah', gender='F', school_class=self.klass)
        Guardian.objects.create(
            student=self.student, name='Parent User', relationship='mother',
            email='parent@test.edu.gh', phone='0244000111', is_primary=True)
        self.invoice = Invoice.objects.create(
            student=self.student, term=self.term, status='issued', due_date=date(2026, 10, 1))
        InvoiceLine.objects.create(invoice=self.invoice, description='Tuition', amount=Decimal('1000'))
        self.invoice.recompute_totals()
        self.client = APIClient()

    def auth(self, user):
        self.client.force_authenticate(user=user)

    def grant(self, role, *modules):
        """Give a role extra modules in the access grid, as the Super Administrator would."""
        from accounts.models import RoleAccess
        mods = RoleAccess.modules_for(role) + [m for m in modules if m not in RoleAccess.modules_for(role)]
        RoleAccess.objects.update_or_create(role=role, defaults={'modules': mods})
        for v in vars(self).values():          # drop each test user's cached module list
            if hasattr(v, '_allowed_modules'):
                del v._allowed_modules


class MomoCapabilityTests(ApiTestBase):
    def test_momo_requires_invoice_and_valid_amount(self):
        self.auth(self.admin)
        url = '/api/v1/billing/momo/'
        r = self.client.post(url, {'phone': '0244000111'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post(url, {'phone': '0244000111', 'invoice': self.invoice.id, 'amount': '1500'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('exceeds', r.data['detail'])

    @patch('api.views.ops.request_momo')
    def test_momo_request_creates_pending_transaction_and_audit(self, mock_request):
        mock_request.return_value = {
            'ok': True, 'transaction_id': 'HT-100', 'hubtel_ref': 'REF-100',
            'response_code': '0000', 'response_message': 'Pending approval'}
        self.auth(self.admin)
        r = self.client.post('/api/v1/billing/momo/', {
            'phone': '0244000111', 'invoice': self.invoice.id, 'amount': '400',
        }, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        mt = MomoTransaction.objects.get(transaction_id='HT-100')
        self.assertEqual(mt.status, 'pending')
        self.assertEqual(mt.amount, Decimal('400'))
        self.assertTrue(AuditLog.objects.filter(action='momo.requested', object_id=str(self.invoice.id)).exists())

    def test_hubtel_callback_reconciles_once_and_handles_failure(self):
        pending = MomoTransaction.objects.create(
            invoice=self.invoice, provider='mtn', phone='0244000111',
            amount=Decimal('400'), transaction_id='HT-200', status='pending')
        failed = MomoTransaction.objects.create(
            invoice=self.invoice, provider='mtn', phone='0244000111',
            amount=Decimal('100'), transaction_id='HT-201', status='pending')
        url = '/api/v1/billing/hubtel/callback/'
        payload = {'ResponseCode': '0000', 'ClientReference': 'HT-200', 'TransactionId': 'HUB-200', 'Message': 'Paid'}
        r = self.client.post(url, payload, format='json')
        self.assertEqual(r.status_code, 200)
        pending.refresh_from_db(); self.invoice.refresh_from_db()
        self.assertEqual(pending.status, 'completed')
        self.assertIsNotNone(pending.payment)
        self.assertEqual(self.invoice.amount_paid, Decimal('400'))
        self.assertEqual(self.invoice.status, 'partial')
        self.assertEqual(Payment.objects.filter(invoice=self.invoice, status='completed').count(), 1)
        # duplicate callback must not create a second payment
        r = self.client.post(url, payload, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Payment.objects.filter(invoice=self.invoice, status='completed').count(), 1)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('400'))
        # failure path
        r = self.client.post(url, {'Status': 'failed', 'ClientReference': 'HT-201', 'Message': 'Declined'}, format='json')
        self.assertEqual(r.status_code, 200)
        failed.refresh_from_db(); self.invoice.refresh_from_db()
        self.assertEqual(failed.status, 'failed')
        self.assertEqual(self.invoice.amount_paid, Decimal('400'))
        self.assertTrue(AuditLog.objects.filter(action='momo.callback').exists())
        self.assertTrue(AuditLog.objects.filter(action='momo.callback.failed').exists())
        # unknown transaction is acknowledged and ignored
        r = self.client.post(url, {'ResponseCode': '0000', 'ClientReference': 'NOPE'}, format='json')
        self.assertEqual(r.status_code, 200)


class AuditAndPaymentTests(ApiTestBase):
    def test_invoice_payment_updates_invoice_logs_audit_and_audit_endpoint_is_admin_only(self):
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {
            'amount': '250', 'method': 'cash', 'reference': 'R-1'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('250'))
        self.assertEqual(self.invoice.status, 'partial')
        log = AuditLog.objects.get(action='payment.recorded')
        self.assertEqual(log.actor, self.admin)
        # Administrators are not given the audit trail by default (least privilege) ...
        self.assertEqual(self.client.get('/api/v1/audit/').status_code, 403)
        # ... until the Super Administrator grants it in the access grid.
        self.grant('admin', 'audit')
        r = self.client.get('/api/v1/audit/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(row['action'] == 'payment.recorded' for row in r.data['results']))

        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/audit/').status_code, 403)


class PortalTests(ApiTestBase):
    def test_portal_returns_only_linked_children_with_their_records(self):
        session = AttendanceSession.objects.create(
            school_class=self.klass, term=self.term, date=date(2026, 10, 5), taken_by=self.teacher)
        AttendanceRecord.objects.create(session=session, student=self.student, status='P')
        session_2 = AttendanceSession.objects.create(
            school_class=self.klass, term=self.term, date=date(2026, 10, 6), taken_by=self.teacher)
        AttendanceRecord.objects.create(session=session_2, student=self.student, status='P')
        other = Student.objects.create(
            admission_no='NIS/2026/0002', full_name='Kojo Other', gender='M', school_class=self.klass)

        self.auth(self.parent)
        r = self.client.get('/api/v1/portal/children/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data['children']), 1)
        child = r.data['children'][0]
        self.assertEqual(child['id'], self.student.id)
        self.assertEqual(child['attendance']['total_marked'], 2)
        self.assertEqual(child['attendance']['present_pct'], 100.0)
        self.assertEqual(Decimal(child['fees']['outstanding']), Decimal('1000'))
        self.assertEqual(child['fees']['invoices'][0]['number'], self.invoice.number)
        self.assertNotIn(other.id, [c['id'] for c in r.data['children']])

        self.auth(self.outsider)
        r = self.client.get('/api/v1/portal/children/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['children'], [])

        self.auth(None)
        r = self.client.get('/api/v1/portal/children/')
        self.assertIn(r.status_code, (401, 403))


class ImportTests(ApiTestBase):
    def test_student_import_preview_commit_and_permissions(self):
        url = '/api/v1/import/students/'
        rows = [
            {'full_name': 'Kofi Boateng', 'gender': 'M', 'class_name': 'JHS 1A', 'admission_no': 'IMP/2026/0001'},
            {'full_name': '', 'gender': 'X', 'class_name': 'Missing class'},
        ]
        self.auth(self.admin)
        r = self.client.post(url, {'rows': rows, 'dry_run': True}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['valid'], 1)
        self.assertEqual(r.data['invalid'], 1)
        self.assertFalse(Student.objects.filter(admission_no='IMP/2026/0001').exists())

        r = self.client.post(url, {'rows': rows}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['created'], 1)
        imported = Student.objects.get(admission_no='IMP/2026/0001')
        self.assertEqual(imported.school_class, self.klass)
        self.assertEqual(imported.stage, 'enrolled')

        self.auth(self.teacher)
        r = self.client.post(url, {'rows': rows}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_student_import_accepts_csv_upload(self):
        self.auth(self.admin)
        csv_bytes = 'full_name,gender,class_name,admission_no\nEsi Test,F,JHS 1A,IMP/CSV/1\n'.encode('utf-8-sig')
        upload = SimpleUploadedFile('students.csv', csv_bytes, content_type='text/csv')
        r = self.client.post('/api/v1/import/students/', {'file': upload}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['created'], 1)
        self.assertEqual(Student.objects.get(admission_no='IMP/CSV/1').gender, 'F')


class OperationsModuleTests(ApiTestBase):
    def test_operations_records_are_admin_managed_and_staff_readable(self):
        self.grant('teacher', 'operations')
        self.auth(self.admin)
        r = self.client.post('/api/v1/library-books/', {
            'title': 'Gateway to English', 'author': 'Ministry of Education',
            'total_copies': 5, 'available_copies': 4, 'category': 'Textbook'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        book_id = r.data['id']
        r = self.client.post('/api/v1/library-books/', {
            'title': 'Bad copy count', 'total_copies': 1, 'available_copies': 3}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/v1/transport-routes/', {
            'name': 'Adenta – School', 'driver_name': 'Kojo Driver', 'capacity': 30, 'fee_amount': '450'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/boarding-houses/', {
            'name': 'St. Paul House', 'gender': 'boys', 'capacity': 40}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/inventory-items/', {
            'name': 'Exercise books', 'category': 'Stationery', 'quantity': 4, 'unit': 'packs', 'reorder_level': 5}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(r.data['low_stock'])

        self.auth(self.teacher)
        r = self.client.get('/api/v1/library-books/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['count'], 1)
        r = self.client.patch(f'/api/v1/library-books/{book_id}/', {'title': 'Changed'}, format='json')
        self.assertEqual(r.status_code, 403)
        # without the Library & inventory module a teacher cannot read it either
        from accounts.models import RoleAccess
        RoleAccess.objects.filter(role='teacher').update(modules=['dashboard', 'students'])
        self.grant('teacher')
        self.assertEqual(self.client.get('/api/v1/library-books/').status_code, 403)


class ExportTests(ApiTestBase):
    def test_csv_exports_are_role_scoped(self):
        self.auth(self.admin)
        r = self.client.get('/api/v1/exports/students/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r['Content-Type'].startswith('text/csv'))
        body = r.content.decode('utf-8-sig')
        self.assertIn('Ama Mensah', body)
        self.assertIn('NIS/2026/0001', body)

        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/exports/attendance/').status_code, 200)
        self.assertEqual(self.client.get('/api/v1/exports/invoices/').status_code, 403)

        self.auth(self.parent)
        self.assertEqual(self.client.get('/api/v1/exports/students/').status_code, 403)


class TimetableClashTests(ApiTestBase):
    def test_teacher_room_and_class_clashes_are_rejected(self):
        period = Period.objects.create(name='Period 1', start_time=time(8, 0), end_time=time(8, 45), position=1)
        maths = Subject.objects.create(name='Mathematics', code='MTH')
        english = Subject.objects.create(name='English', code='ENG')
        second_teacher = User.objects.create_user(
            email='teacher2@test.edu.gh', password='pass12345', full_name='Teacher Two', role='teacher')
        self.auth(self.admin)
        url = '/api/v1/lessons/'
        base = {'day': 1, 'period': period.id, 'teacher': self.teacher.id, 'room': 'Room 1'}
        r = self.client.post(url, {**base, 'school_class': self.klass.id, 'subject': maths.id}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        # same teacher, same slot, another class
        r = self.client.post(url, {**base, 'school_class': self.klass_b.id, 'subject': english.id}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('teacher', r.data)
        # same room, another teacher, another class
        r = self.client.post(url, {
            **base, 'teacher': second_teacher.id, 'school_class': self.klass_b.id, 'subject': english.id,
        }, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('room', r.data)

class FoundationHardeningTests(ApiTestBase):
    def test_teacher_only_sees_assigned_classes_and_students(self):
        other_teacher = User.objects.create_user(
            email='teacher3@test.edu.gh', password='pass12345', full_name='Teacher Three', role='teacher')
        self.klass.class_teacher = self.teacher
        self.klass.save(update_fields=['class_teacher'])
        other_student = Student.objects.create(
            admission_no='NIS/2026/0003', full_name='Other Class Student', gender='M', school_class=self.klass_b)

        self.auth(self.teacher)
        r = self.client.get('/api/v1/classes/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual([c['id'] for c in r.data['results']], [self.klass.id])
        r = self.client.get('/api/v1/students/')
        self.assertEqual([s['id'] for s in r.data['results']], [self.student.id])

        self.auth(self.admin)
        self.assertEqual(len(self.client.get('/api/v1/classes/').data['results']), 2)
        self.assertIn(other_student.id, [s['id'] for s in self.client.get('/api/v1/students/').data['results']])
        self.auth(other_teacher)
        self.assertEqual(self.client.get('/api/v1/students/').data['results'], [])

    @override_settings(HUBTEL_CALLBACK_SECRET='secret-123')
    def test_hubtel_callback_requires_valid_signature_when_secret_configured(self):
        MomoTransaction.objects.create(
            invoice=self.invoice, provider='mtn', phone='0244000111',
            amount=Decimal('100'), transaction_id='SIG-1', status='pending')
        url = '/api/v1/billing/hubtel/callback/'
        payload = {'ResponseCode': '0000', 'ClientReference': 'SIG-1'}
        raw = json.dumps(payload)
        r = self.client.post(url, data=raw, content_type='application/json')
        self.assertEqual(r.status_code, 403)
        signature = hmac.new(b'secret-123', raw.encode(), hashlib.sha256).hexdigest()
        r = self.client.post(url, data=raw, content_type='application/json', HTTP_X_HUBTEL_SIGNATURE=f'sha256={signature}')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Invoice.objects.get(pk=self.invoice.pk).amount_paid, Decimal('100'))

    def test_background_job_queue_handles_email_and_runs_queued_jobs(self):
        job = enqueue('email.send', {'to': ['parent@test.edu.gh'], 'subject': 'Test', 'body': 'Hello'})
        self.assertEqual(job.status, 'done')
        self.assertTrue(EmailLog.objects.filter(to_email='parent@test.edu.gh', status='sent').exists())

        full = BackgroundJob.objects.create(task='email.send', payload={'to': [], 'subject': 'Fail', 'body': ''})
        full.status = BackgroundJob.Status.QUEUED; full.save()
        process_queued()
        full.refresh_from_db()
        self.assertIn(full.status, ('failed', 'done'))


class FinanceDocumentWorkflowTests(ApiTestBase):
    def test_bulk_billing_applies_fee_discount_and_tracks_balance(self):
        from billing.models import FeeItem
        FeeItem.objects.create(name='Tuition', category='tuition', amount=Decimal('500'))
        FeeDiscount.objects.create(student=self.student, name='Bursary', kind='percent', value=Decimal('20'))
        self.invoice.delete()
        self.auth(self.admin)
        r = self.client.post('/api/v1/billing/bulk/', {}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        inv = Invoice.objects.get(student=self.student)
        self.assertEqual(inv.total_amount, Decimal('500'))
        self.assertEqual(inv.discount_amount, Decimal('100'))
        self.assertEqual(inv.balance, Decimal('400'))
        r = self.client.get('/api/v1/billing/summary/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Decimal(str(r.data['billed'])), Decimal('400'))
        self.assertEqual(Decimal(str(r.data['discounts'])), Decimal('100'))

    def test_invoice_and_receipt_pdf_and_email(self):
        self.auth(self.admin)
        r = self.client.get(f'/api/v1/invoices/{self.invoice.id}/pdf/', {'kind': 'receipt'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))

        Guardian.objects.filter(student=self.student).update(email='')
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/email/')
        self.assertEqual(r.status_code, 400)

        Guardian.objects.filter(student=self.student).update(email='parent@test.edu.gh')
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/email/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['queued'], 1)
        self.assertTrue(EmailLog.objects.filter(kind='receipt').exists())

    def test_report_card_pdf_and_bulk_email(self):
        exam_type = ExamType.objects.create(name='End of Term', short_code='EOT')
        exam = Exam.objects.create(name='Term 1 Exam', exam_type=exam_type, term=self.term,
                                   school_class=self.klass, start_date=date(2026, 10, 1), end_date=date(2026, 10, 5))
        subject = Subject.objects.create(name='Mathematics', code='MATH')
        paper = ExamPaper.objects.create(exam=exam, subject=subject, total_marks=100, pass_mark=40)
        Score.objects.create(paper=paper, student=self.student, raw_score=Decimal('72'))
        Guardian.objects.filter(student=self.student).update(email='parent@test.edu.gh')

        self.auth(self.admin)
        r = self.client.get(f'/api/v1/results/report-card/{self.student.id}/pdf/', {'exam': exam.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        r = self.client.get(f'/api/v1/exams/{exam.id}/report-cards.pdf/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
        r = self.client.post(f'/api/v1/exams/{exam.id}/report-cards/email/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['queued'], 1)


class PortalExtendedTests(ApiTestBase):
    def test_portal_pay_scope_and_momo_request(self):
        self.auth(self.parent)
        with patch('api.views.portal.request_momo') as mock_request:
            mock_request.return_value = {'ok': True, 'transaction_id': 'PORTAL-1', 'hubtel_ref': 'REF-1', 'response_code': '0000'}
            r = self.client.post('/api/v1/portal/pay/', {'invoice': self.invoice.id, 'phone': '0244000111'}, format='json')
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data['transaction_id'], 'PORTAL-1')
        self.auth(self.outsider)
        r = self.client.post('/api/v1/portal/pay/', {'invoice': self.invoice.id, 'phone': '0200000000'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_portal_homework_upload_and_quiz_submit(self):
        assignment = Assignment.objects.create(
            title='Fractions', subject=Subject.objects.create(name='Maths', code='M'), school_class=self.klass,
            due_date=date(2027, 1, 10), status='published', total_marks=10)
        quiz = Quiz.objects.create(
            title='Quick quiz', subject=assignment.subject, school_class=self.klass, is_published=True,
            questions=[
                {'question': '2+2?', 'options': ['3', '4'], 'answer': 1, 'marks': 2},
                {'question': '3+3?', 'options': ['6', '7'], 'answer': 0, 'marks': 1},
            ])
        self.auth(self.parent)
        r = self.client.get('/api/v1/portal/children/')
        child = r.data['children'][0]
        self.assertEqual(child['quizzes'][0]['id'], quiz.id)
        r = self.client.get(f'/api/v1/portal/quizzes/{quiz.id}/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data['questions']), 2)
        r = self.client.post(f'/api/v1/portal/quizzes/{quiz.id}/submit/', {'answers': [1, 0]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(str(r.data['score'])), Decimal('3'))
        r = self.client.post(f'/api/v1/portal/quizzes/{quiz.id}/submit/', {'answers': [1, 0]}, format='json')
        self.assertEqual(r.status_code, 400)

        upload = SimpleUploadedFile('answer.txt', b'My answer', content_type='text/plain')
        r = self.client.post('/api/v1/portal/homework/submit/', {
            'assignment': assignment.id, 'submission_text': 'Four'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Submission.objects.get(assignment=assignment).status, 'submitted')
        r = self.client.post('/api/v1/portal/homework/submit/', {
            'assignment': assignment.id, 'attachment': upload}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)


class PayrollAndOperationsTests(ApiTestBase):
    def test_payroll_process_creates_deductions_and_payslips(self):
        StaffProfile.objects.create(user=self.teacher, job_title='Teacher', monthly_salary=Decimal('2000'))
        StaffProfile.objects.create(user=self.admin, job_title='Admin', monthly_salary=Decimal('3000'))
        self.auth(self.admin)
        r = self.client.post('/api/v1/payroll-runs/process/', {'month': 10, 'year': 2026}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['payslips'], 2)
        self.assertEqual(Payslip.objects.count(), 2)
        slip = Payslip.objects.get(staff__user=self.teacher)
        self.assertEqual(slip.ssnit, Decimal('110.00'))
        self.assertGreater(slip.paye, 0)
        self.assertEqual(slip.net + slip.ssnit + slip.paye, slip.gross)
        r = self.client.post('/api/v1/payroll-runs/process/', {'month': 10, 'year': 2026}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_library_loan_return_and_stock_movements(self):
        book = LibraryBook.objects.create(title='English', total_copies=2, available_copies=2)
        item = InventoryItem.objects.create(name='Chalk', quantity=10, unit='boxes')
        route = TransportRoute.objects.create(name='Adenta', capacity=30)
        house = BoardingHouse.objects.create(name='St Paul', capacity=40)
        self.auth(self.admin)
        r = self.client.post('/api/v1/library-loans/', {
            'book': book.id, 'student': self.student.id, 'due_on': '2026-10-20'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        book.refresh_from_db(); self.assertEqual(book.available_copies, 1)
        r = self.client.post(f"/api/v1/library-loans/{r.data['id']}/return_book/", {'fine_amount': '5'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        book.refresh_from_db(); self.assertEqual(book.available_copies, 2)

        r = self.client.post('/api/v1/stock-movements/', {
            'item': item.id, 'kind': 'out', 'quantity': 3}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        item.refresh_from_db(); self.assertEqual(item.quantity, 7)
        r = self.client.post('/api/v1/stock-movements/', {
            'item': item.id, 'kind': 'in', 'quantity': 5}, format='json')
        item.refresh_from_db(); self.assertEqual(item.quantity, 12)

        r = self.client.post('/api/v1/transport-assignments/', {
            'route': route.id, 'student': self.student.id, 'stop_name': 'Junction'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/boarding-allocations/', {
            'house': house.id, 'student': self.student.id, 'bed_no': 'B-12'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)


class AdmissionsAndReportsTests(ApiTestBase):
    def test_enquiry_offer_sends_email_and_sms(self):
        from enquiries.models import Enquiry, EnquiryDocument
        enq = Enquiry.objects.create(student_name='Kofi', parent_name='Mensah', phone='0244000222',
                                     email='mensah@test.edu.gh', desired_class='JHS 1')
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/enquiries/{enq.id}/offer/')
        self.assertEqual(r.status_code, 200, r.data)
        enq.refresh_from_db()
        self.assertEqual(enq.status, 'offered')
        self.assertIsNotNone(enq.offer_sent_at)
        self.assertTrue(EmailLog.objects.filter(kind='admission').exists())
        self.assertTrue(SmsMessage.objects.filter(phone='0244000222').exists())
        upload = SimpleUploadedFile('birth.pdf', b'%PDF-1.4', content_type='application/pdf')
        r = self.client.post('/api/v1/enquiry-documents/', {
            'enquiry': enq.id, 'title': 'Birth certificate', 'file': upload}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(EnquiryDocument.objects.count(), 1)

    def test_report_builder_returns_selected_columns(self):
        self.auth(self.admin)
        r = self.client.get('/api/v1/exports/builder/', {'dataset': 'students', 'columns': 'full_name,class_name'})
        self.assertEqual(r.status_code, 200)
        body = r.content.decode('utf-8-sig')
        self.assertTrue(body.startswith('Full name,Class'))
        self.assertIn('Ama Mensah', body)
        self.assertNotIn('Admission no', body)
        self.auth(self.teacher)
        r = self.client.get('/api/v1/exports/builder/', {'dataset': 'payslips'})
        self.assertEqual(r.status_code, 403)

class ScaleFeatureTests(ApiTestBase):
    def test_campus_crud_and_class_assignment_filter(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/campuses/', {'name': 'Main Campus', 'code': 'MAIN', 'head_name': 'Head'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        campus_id = r.data['id']
        r = self.client.patch(f'/api/v1/classes/{self.klass.id}/', {'campus': campus_id}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.get('/api/v1/classes/', {'campus': campus_id})
        self.assertEqual([c['id'] for c in r.data['results']], [self.klass.id])
        self.assertIn('campus_name', r.data['results'][0])
        self.auth(self.teacher)
        self.assertEqual(self.client.post('/api/v1/campuses/', {'name': 'X', 'code': 'X'}, format='json').status_code, 403)

    def test_ges_and_waec_exports(self):
        jhs3 = SchoolClass.objects.create(program=self.program, name='JHS 3A')
        Student.objects.create(admission_no='NIS/2026/0100', full_name='Candidate One', gender='M', school_class=jhs3)
        self.auth(self.admin)
        r = self.client.get('/api/v1/exports/ges_enrolment/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('JHS 1A', r.content.decode('utf-8-sig'))
        r = self.client.get('/api/v1/exports/waec_candidates/')
        self.assertEqual(r.status_code, 200)
        self.assertIn('Candidate One', r.content.decode('utf-8-sig'))
        self.auth(self.parent)
        self.assertEqual(self.client.get('/api/v1/exports/ges_enrolment/').status_code, 403)

    def test_notifications_list_and_mark_read(self):
        from api.notifications import queue_notification
        queue_notification(user_id=self.parent.id, title='Fee reminder', body='Please pay', kind='fees')
        self.auth(self.parent)
        r = self.client.get('/api/v1/notifications/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['count'], 1)
        nid = r.data['results'][0]['id']
        r = self.client.post(f'/api/v1/notifications/{nid}/read/')
        self.assertEqual(r.status_code, 200)
        self.assertIsNotNone(r.data['read_at'])
        r = self.client.post('/api/v1/notifications/read_all/')
        self.assertEqual(r.status_code, 200)
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/notifications/').data['count'], 0)

class ExternalIntegrationTests(ApiTestBase):
    def test_integration_registry_preview_and_sandbox_submit(self):
        self.auth(self.admin)
        self.assertEqual(self.client.get('/api/v1/integrations/').status_code, 403)   # not granted by default
        self.grant('admin', 'integrations')
        r = self.client.get('/api/v1/integrations/')
        self.assertEqual(r.status_code, 200)
        keys = [i['key'] for i in r.data['results']]
        self.assertEqual(set(keys), {'ges', 'waec', 'gra', 'ssnit', 'bank'})
        ges = next(i for i in r.data['results'] if i['key'] == 'ges')
        r = self.client.get(f"/api/v1/integrations/{ges['id']}/preview/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['payload']['report'], 'GES enrolment return')
        self.assertTrue(r.data['reference'].startswith('GES-'))
        r = self.client.post(f"/api/v1/integrations/{ges['id']}/submit/", {}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['status'], 'simulated')
        self.assertTrue(r.data['reference'].startswith('GES-'))
        r = self.client.get('/api/v1/integrations/submissions/')
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.data['results']), 1)
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/integrations/').status_code, 403)

    def test_integration_live_submission_uses_configured_endpoint(self):
        from unittest.mock import patch
        from integrations.services import ensure_integrations
        integrations = ensure_integrations()
        bank = integrations['bank']
        bank.base_url = 'https://bank.example.test/credit-file'
        bank.api_key = 'secret-key'
        bank.mode = 'live'
        bank.enabled = True
        bank.save()
        class FakeResponse:
            status_code = 200
            text = '{"ok": true}'
            def json(self): return {'ok': True}
        self.grant('admin', 'integrations')
        self.auth(self.admin)
        with patch('integrations.services.requests.post', return_value=FakeResponse()) as post:
            r = self.client.post(f'/api/v1/integrations/{bank.id}/submit/', {}, format='json')
            self.assertEqual(r.status_code, 201, r.data)
            self.assertEqual(r.data['status'], 'sent')
            post.assert_called_once()

    def test_bank_statement_import_matches_invoice(self):
        Guard = None
        self.auth(self.admin)
        csv_bytes = ('date,reference,narration,amount\n'
                     f'2026-10-05,{self.invoice.number},Tuition payment,1000.00\n'
                     '2026-10-06,UNKNOWN-REF,Unknown payment,50.00\n').encode()
        upload = SimpleUploadedFile('statement.csv', csv_bytes, content_type='text/csv')
        r = self.client.post('/api/v1/integrations/bank/import/', {'bank_name': 'GCB Bank', 'file': upload}, format='multipart')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['rows_total'], 2)
        self.assertEqual(r.data['rows_matched'], 1)
        self.assertEqual(r.data['rows_unmatched'], 1)
        line = r.data['lines'][0]
        self.assertEqual(line['matched_invoice'], self.invoice.id)


class WebPushTests(ApiTestBase):
    def test_push_key_subscribe_status_and_test(self):
        self.auth(self.parent)
        r = self.client.get('/api/v1/push/key/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data['public_key'])
        sub = {'endpoint': 'https://push.example.test/sub/1', 'keys': {'p256dh': 'Bfake', 'auth': 'fake-auth'}}
        r = self.client.post('/api/v1/push/subscribe/', sub, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.get('/api/v1/push/status/')
        self.assertEqual(r.data['subscriptions'], 1)
        from django.test import override_settings
        from messaging.models import PushSubscription
        self.assertTrue(PushSubscription.objects.filter(user=self.parent, is_active=True).exists())
        from unittest.mock import patch
        with patch('messaging.webpush.webpush', return_value='ok') as mock_push:
            r = self.client.post('/api/v1/push/test/')
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(r.data['sent'], 1)
            mock_push.assert_called_once()
        r = self.client.post('/api/v1/push/unsubscribe/', {'endpoint': sub['endpoint']}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get('/api/v1/push/status/').data['subscriptions'], 0)

    def test_notification_delivery_also_calls_web_push(self):
        from api.notifications import queue_notification
        from unittest.mock import patch
        self.auth(self.parent)
        self.client.post('/api/v1/push/subscribe/', {
            'endpoint': 'https://push.example.test/sub/2', 'keys': {'p256dh': 'Bfake', 'auth': 'fake'}}, format='json')
        with patch('messaging.webpush.webpush', return_value='ok') as mock_push:
            queue_notification(user_id=self.parent.id, title='Fee reminder', body='Pay now', kind='fees')
            mock_push.assert_called_once()


class FullCampusScopingTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        from schoolsettings.models import Campus
        self.campus_a = Campus.objects.create(name='Main Campus', code='MAIN')
        self.campus_b = Campus.objects.create(name='Annex Campus', code='ANNEX')
        self.klass.campus = self.campus_a; self.klass.save(update_fields=['campus'])
        self.klass_b.campus = self.campus_b; self.klass_b.save(update_fields=['campus'])
        self.student.campus = self.campus_a; self.student.save(update_fields=['campus'])
        self.student_b = Student.objects.create(
            admission_no='NIS/2026/0200', full_name='Annex Student', gender='M', school_class=self.klass_b, campus=self.campus_b)
        # invoice for annex student
        from billing.models import Invoice, InvoiceLine
        self.annex_inv = Invoice.objects.create(student=self.student_b, term=self.term, status='issued', total_amount=Decimal('300'))
        InvoiceLine.objects.create(invoice=self.annex_inv, description='Tuition', amount=Decimal('300'))
        self.annex_inv.recompute_totals()
        self.annex_inv.discount_amount = Decimal('0'); self.annex_inv.status = 'issued'; self.annex_inv.save()
        Payment.objects.create(invoice=self.annex_inv, amount=Decimal('100'), method='cash', status='completed')
        self.annex_inv.recompute_totals()

    def test_campus_header_filters_lists_and_summaries(self):
        self.auth(self.admin)
        headers = {'HTTP_X_CAMPUS_ID': str(self.campus_a.id)}
        r = self.client.get('/api/v1/students/', **headers)
        self.assertEqual([s['id'] for s in r.data['results']], [self.student.id])
        r = self.client.get('/api/v1/classes/', **headers)
        self.assertEqual([c['id'] for c in r.data['results']], [self.klass.id])
        r = self.client.get('/api/v1/invoices/', **headers)
        self.assertEqual([i['id'] for i in r.data['results']], [self.invoice.id])
        r = self.client.get('/api/v1/payments/', **headers)
        self.assertEqual(r.data['count'], 0)
        r = self.client.get('/api/v1/billing/summary/', **headers)
        self.assertEqual(Decimal(str(r.data['billed'])), Decimal('1000'))
        r = self.client.get('/api/v1/analytics/overview/', **headers)
        self.assertEqual(r.data['students_total'], 1)
        r = self.client.get('/api/v1/dashboard/analytics/', **headers)
        self.assertEqual(r.data['kpis']['students_total'], 1)
        r = self.client.get('/api/v1/exports/students/', **headers)
        body = r.content.decode('utf-8-sig')
        self.assertIn('Ama Mensah', body)
        self.assertNotIn('Annex Student', body)

        # No header returns both campuses
        r = self.client.get('/api/v1/students/')
        self.assertEqual(r.data['count'], 2)
        # Header for annex returns only annex
        r = self.client.get('/api/v1/students/', HTTP_X_CAMPUS_ID=str(self.campus_b.id))
        self.assertEqual([s['id'] for s in r.data['results']], [self.student_b.id])
        r = self.client.get('/api/v1/billing/summary/', HTTP_X_CAMPUS_ID=str(self.campus_b.id))
        self.assertEqual(Decimal(str(r.data['billed'])), Decimal('300'))
        self.assertEqual(Decimal(str(r.data['collected'])), Decimal('100'))
        self.assertEqual(Decimal(str(r.data['outstanding'])), Decimal('200'))


class PhaseTwoPayrollTests(ApiTestBase):
    """SSNIT tiers, printable payslips and payslip e-mail."""

    def _run(self):
        StaffProfile.objects.create(user=self.teacher, staff_no='T-001', job_title='Teacher', monthly_salary=Decimal('2000'))
        StaffProfile.objects.create(user=self.admin, staff_no='A-001', job_title='Admin', monthly_salary=Decimal('3000'))
        self.auth(self.admin)
        r = self.client.post('/api/v1/payroll-runs/process/', {'month': 11, 'year': 2026}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data['run']['id']

    def test_ssnit_tiers_and_paye(self):
        self._run()
        slip = Payslip.objects.get(staff__user=self.teacher)
        self.assertEqual(slip.ssnit, Decimal('110.00'))          # 5.5% employee
        self.assertEqual(slip.employer_ssnit, Decimal('260.00'))  # 13% employer
        self.assertEqual(slip.tier1, Decimal('270.00'))           # 13.5% to SSNIT
        self.assertEqual(slip.tier2, Decimal('100.00'))           # 5% to trustee
        self.assertEqual(slip.tier1 + slip.tier2, slip.ssnit + slip.employer_ssnit)
        self.assertEqual(slip.paye, Decimal('221.50'))
        self.assertEqual(slip.net, Decimal('1668.50'))
        self.assertEqual(slip.run.total_employer_ssnit, Decimal('650.00'))

    def test_payslip_pdfs_and_permissions(self):
        run_id = self._run()
        r = self.client.get(f'/api/v1/payroll-runs/{run_id}/payslips.pdf/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.content.startswith(b'%PDF'))
        own = Payslip.objects.get(staff__user=self.teacher)
        other = Payslip.objects.get(staff__user=self.admin)
        self.auth(self.teacher)
        self.assertEqual(self.client.get(f'/api/v1/payslips/{own.id}/pdf/').status_code, 200)
        self.assertEqual(self.client.get(f'/api/v1/payslips/{other.id}/pdf/').status_code, 403)
        self.assertEqual(self.client.get(f'/api/v1/payroll-runs/{run_id}/payslips.pdf/').status_code, 403)
        r = self.client.get('/api/v1/payslips/mine/')
        self.assertEqual([s['id'] for s in r.data], [own.id])

    def test_email_payslips_to_staff(self):
        run_id = self._run()
        r = self.client.post(f'/api/v1/payroll-runs/{run_id}/payslips/email/')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['queued'], 2)
        process_queued()
        self.assertEqual(EmailLog.objects.filter(kind='payslip').count(), 2)
        self.assertFalse(Payslip.objects.filter(emailed_at__isnull=True).exists())


class PhaseTwoReceiptTests(ApiTestBase):
    def test_recorded_payment_sends_receipt_to_guardian(self):
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '300', 'method': 'cash'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        process_queued()
        self.assertTrue(EmailLog.objects.filter(kind='receipt', to_email='parent@test.edu.gh').exists())
        sms = SmsMessage.objects.filter(phone='0244000111').last()
        self.assertIsNotNone(sms)
        self.assertIn('GHS 300.00', sms.body)
        self.assertIn('GHS 700.00', sms.body)

    def test_receipt_can_be_switched_off(self):
        self.auth(self.admin)
        self.client.post(f'/api/v1/invoices/{self.invoice.id}/pay/', {'amount': '100', 'method': 'cash', 'notify': False}, format='json')
        process_queued()
        self.assertFalse(EmailLog.objects.filter(kind='receipt').exists())


class TimetableGeneratorTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        from timetable.models import SubjectLoad
        self.periods = [Period.objects.create(name=f'P{i}', start_time=time(8 + i, 0), end_time=time(8 + i, 50), position=i)
                        for i in range(1, 5)]
        Period.objects.create(name='Break', start_time=time(13, 0), end_time=time(13, 30), position=9, is_break=True)
        self.maths = Subject.objects.create(name='Mathematics')
        self.english = Subject.objects.create(name='English')
        self.t2 = User.objects.create_user(email='t2@test.edu.gh', password='pass12345', full_name='Teacher Two', role='teacher')
        # One maths teacher shared by both classes: 2 × 6 periods in 20 slots.
        for k in (self.klass, self.klass_b):
            SubjectLoad.objects.create(school_class=k, subject=self.maths, teacher=self.teacher, periods_per_week=6, max_per_day=2)
            SubjectLoad.objects.create(school_class=k, subject=self.english, teacher=self.t2, periods_per_week=5, max_per_day=1)

    def test_preview_then_apply_without_clashes(self):
        from timetable.models import Lesson
        self.auth(self.admin)
        r = self.client.post('/api/v1/timetable/generate/', {'classes': 'all'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['placed']), 22)
        self.assertEqual(r.data['unplaced'], [])
        self.assertFalse(Lesson.objects.exists())          # preview saves nothing

        r = self.client.post('/api/v1/timetable/generate/', {'classes': 'all', 'apply': True}, format='json')
        self.assertTrue(r.data['applied'])
        self.assertEqual(Lesson.objects.count(), 22)
        # No teacher is in two places, English at most once a day per class.
        slots = list(Lesson.objects.values_list('teacher_id', 'day', 'period_id'))
        self.assertEqual(len(slots), len(set(slots)))
        for k in (self.klass, self.klass_b):
            for d in range(1, 6):
                self.assertLessEqual(Lesson.objects.filter(school_class=k, subject=self.english, day=d).count(), 1)
        r = self.client.get('/api/v1/timetable/clashes/')
        self.assertEqual(r.data['clashes'], [])

    def test_impossible_load_is_reported_not_forced(self):
        from timetable.models import SubjectLoad
        SubjectLoad.objects.filter(subject=self.maths).update(periods_per_week=12, max_per_day=4)
        self.auth(self.admin)
        r = self.client.post('/api/v1/timetable/generate/', {'classes': [self.klass.id, self.klass_b.id]}, format='json')
        self.assertEqual(len(r.data['unplaced']), 4)        # one teacher, 20 slots, 24 periods asked
        self.assertIn('teacher', r.data['unplaced'][0]['reason'])
        r = self.client.get('/api/v1/timetable/clashes/')
        self.assertEqual(r.data['overloads'][0]['kind'], 'teacher')

    def test_only_admins_generate(self):
        self.auth(self.teacher)
        r = self.client.post('/api/v1/timetable/generate/', {'classes': 'all'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_cover_plan_assigns_free_teacher(self):
        from timetable.models import Lesson, Substitution
        self.auth(self.admin)
        self.client.post('/api/v1/timetable/generate/', {'classes': 'all', 'apply': True}, format='json')
        monday = date(2026, 12, 21)
        r = self.client.get('/api/v1/timetable/cover/', {'teacher': self.teacher.id, 'date': monday.isoformat()})
        self.assertEqual(r.status_code, 200)
        expected = Lesson.objects.filter(teacher=self.teacher, day=1).count()
        self.assertEqual(len(r.data['lessons']), expected)
        r = self.client.post('/api/v1/timetable/cover/', {'teacher': self.teacher.id, 'date': monday.isoformat(), 'reason': 'Sick'}, format='json')
        made = r.data['created']
        self.assertEqual(Substitution.objects.filter(date=monday).count(), made)
        for s in Substitution.objects.filter(date=monday):
            self.assertNotEqual(s.substitute_id, self.teacher.id)
            self.assertFalse(Lesson.objects.filter(teacher=s.substitute, day=1, period=s.lesson.period).exists())

    def test_substitution_rejects_busy_teacher_and_wrong_day(self):
        from timetable.models import Lesson
        p = self.periods[0]
        mine = Lesson.objects.create(school_class=self.klass, day=1, period=p, subject=self.maths, teacher=self.teacher)
        Lesson.objects.create(school_class=self.klass_b, day=1, period=p, subject=self.english, teacher=self.t2)
        self.auth(self.admin)
        r = self.client.post('/api/v1/substitutions/', {'lesson': mine.id, 'date': '2026-12-21', 'substitute': self.t2.id}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('substitute', r.data)
        r = self.client.post('/api/v1/substitutions/', {'lesson': mine.id, 'date': '2026-12-22', 'substitute': self.admin.id}, format='json')
        self.assertIn('date', r.data)
        r = self.client.get('/api/v1/timetable/free-teachers/', {'day': 1, 'period': p.id})
        self.assertNotIn(self.t2.id, [t['id'] for t in r.data])


class SystemHealthBackupTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        import tempfile
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self._override = override_settings(BACKUP_DIR=self._tmp.name, MEDIA_ROOT=self._tmp.name + '/media')
        self._override.enable()
        self.addCleanup(self._override.disable)

    def test_health_is_public(self):
        self.client.force_authenticate(user=None)
        r = self.client.get('/api/v1/health/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['database'], 'ok')

    def test_status_warns_without_backup_then_backup_and_download(self):
        self.grant('admin', 'settings')
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/system/status/').status_code, 403)
        self.auth(self.admin)
        r = self.client.get('/api/v1/system/status/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any('No backup' in w['text'] for w in r.data['warnings']))
        r = self.client.post('/api/v1/system/backups/', {}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        name = r.data['name']
        self.assertTrue(r.data['complete'])
        r = self.client.get('/api/v1/system/status/')
        self.assertFalse(any('No backup' in w['text'] for w in r.data['warnings']))
        self.assertEqual(r.data['backups']['latest']['name'], name)
        # Download is for the Super Administrator only
        self.assertEqual(self.client.get(f'/api/v1/system/backups/{name}/download/').status_code, 403)
        boss = User.objects.create_user(email='boss@test.edu.gh', password='pass12345', full_name='Boss', role='superadmin')
        self.auth(boss)
        r = self.client.get(f'/api/v1/system/backups/{name}/download/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/zip')
        self.assertEqual(self.client.get('/api/v1/system/backups/..%2F..%2Fetc/download/').status_code, 404)
        self.assertTrue(AuditLog.objects.filter(action='backup').exists())


# ----------------------------------------------------------------------
# Feature-checklist fixes (Accounts, roles, grading, approval, reports, AI)
# ----------------------------------------------------------------------
class FinanceModuleTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.bursar = User.objects.create_user(
            email='bursar@test.edu.gh', password='pass12345', full_name='Bursar', role='bursar')

    def test_income_expense_canteen_and_reports(self):
        self.auth(self.bursar)
        it = self.client.post('/api/v1/finance/income-types/', {'name': 'Uniform sales'}, format='json')
        self.assertEqual(it.status_code, 201, it.data)
        et = self.client.post('/api/v1/finance/expense-types/', {'name': 'Utilities'}, format='json')
        self.assertEqual(et.status_code, 201, et.data)
        today = date.today().isoformat()
        r = self.client.post('/api/v1/finance/income/', {'income_type': it.data['id'], 'amount': '250', 'date': today}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/finance/expenses/', {'expense_type': et.data['id'], 'amount': '90', 'date': today}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        r = self.client.post('/api/v1/finance/expenses/', {'expense_type': et.data['id'], 'amount': '0', 'date': today}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/v1/finance/canteen/', {'school_class': self.klass.id, 'pupils': 20, 'amount': '120', 'date': today}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        summary = self.client.get('/api/v1/finance/summary/')
        self.assertEqual(summary.status_code, 200)
        rep = self.client.get('/api/v1/finance/report/', {'kind': 'expenses', 'group': 'day'})
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(Decimal(str(rep.data['total'])), Decimal('90'))
        for fmt, ctype in (('xlsx', 'spreadsheetml'), ('pdf', 'pdf'), ('csv', 'csv')):
            f = self.client.get('/api/v1/finance/report/', {'kind': 'income', 'file': fmt})
            self.assertEqual(f.status_code, 200)
            self.assertIn(ctype, f['Content-Type'])
        # a type with entries cannot be deleted
        r = self.client.delete(f"/api/v1/finance/expense-types/{et.data['id']}/")
        self.assertEqual(r.status_code, 400)

    def test_teacher_cannot_reach_finance(self):
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/finance/summary/').status_code, 403)
        self.assertEqual(self.client.get('/api/v1/finance/income/').status_code, 403)


class CustomRoleTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        self.superadmin = User.objects.create_user(
            email='super@test.edu.gh', password='pass12345', full_name='Super', role='superadmin')

    def test_custom_role_controls_modules(self):
        self.auth(self.superadmin)
        r = self.client.post('/api/v1/users/custom-roles/', {'name': 'Accounts Clerk', 'base_role': 'bursar',
                                                              'modules': ['finance', 'billing']}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        role_id = r.data['id']
        r = self.client.patch(f'/api/v1/users/manage/{self.teacher.id}/', {'custom_role': role_id}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.teacher.refresh_from_db()
        self.assertEqual(self.teacher.role, 'bursar')
        self.assertEqual(self.teacher.role_label, 'Accounts Clerk')
        self.assertTrue(self.teacher.can_access('finance'))
        self.assertFalse(self.teacher.can_access('results'))
        # only the super admin may create roles
        self.auth(self.admin)
        r = self.client.post('/api/v1/users/custom-roles/', {'name': 'X', 'base_role': 'teacher'}, format='json')
        self.assertEqual(r.status_code, 403)


class SchoolSetupTests(ApiTestBase):
    def test_grade_scale_assigned_to_class_is_used(self):
        from schoolsettings.models import GradeScale, GradeType, grades_for_class
        GradeType.objects.create(name='A', min_score=80, max_score=100, remark='Excellent')
        GradeType.objects.create(name='F', min_score=0, max_score=79, remark='Fail', is_pass=False)
        self.auth(self.admin)
        r = self.client.post('/api/v1/grade-scales/', {'name': 'Lower Primary', 'copy_default': True,
                                                        'classes': [self.klass_b.id]}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        scale = GradeScale.objects.get(pk=r.data['id'])
        self.assertEqual(scale.grades.count(), 2)
        g = scale.grades.get(name='A'); g.min_score = 70; g.save()
        self.klass_b.refresh_from_db()
        self.assertEqual(self.klass_b.grade_scale_id, scale.id)
        self.assertEqual(min(x.min_score for x in grades_for_class(self.klass_b) if x.name == 'A'), 70)
        self.assertEqual(min(x.min_score for x in grades_for_class(self.klass) if x.name == 'A'), 80)
        r = self.client.get('/api/v1/grades/', {'scale': scale.id})
        self.assertEqual(len(r.data if isinstance(r.data, list) else r.data['results']), 2)

    def test_calendar_and_class_deletes_are_guarded(self):
        self.auth(self.admin)
        r = self.client.delete(f'/api/v1/terms/{self.term.id}/')
        self.assertEqual(r.status_code, 400)
        r = self.client.delete(f'/api/v1/classes/{self.klass.id}/')
        self.assertEqual(r.status_code, 400)
        r = self.client.delete(f'/api/v1/classes/{self.klass_b.id}/')
        self.assertEqual(r.status_code, 204)
        y = self.client.post('/api/v1/academic-years/', {'name': '2027/2028', 'start_date': '2027-09-01', 'end_date': '2028-07-31'}, format='json')
        self.assertEqual(y.status_code, 201, y.data)
        t = self.client.post('/api/v1/terms/', {'academic_year': y.data['id'], 'name': 'first', 'start_date': '2027-09-01', 'end_date': '2027-12-18'}, format='json')
        self.assertEqual(t.status_code, 201, t.data)
        self.assertEqual(self.client.delete(f"/api/v1/academic-years/{y.data['id']}/").status_code, 204)

    def test_student_create_edit_and_guarded_delete(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/students/', {'full_name': 'Kofi Asare', 'gender': 'M', 'school_class': self.klass.id,
                                                   'admission_no': 'NIS/2026/0099'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        sid = r.data['id']
        r = self.client.patch(f'/api/v1/students/{sid}/', {'school_class': self.klass_b.id, 'stage': 'enrolled'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.client.delete(f'/api/v1/students/{self.student.id}/').status_code, 400)
        self.assertEqual(self.client.delete(f'/api/v1/students/{sid}/').status_code, 204)
        self.assertTrue(AuditLog.objects.filter(action='student.delete').exists())

    def test_comment_bank_read_by_teachers_written_by_admins(self):
        self.auth(self.teacher)
        r = self.client.get('/api/v1/comment-bank/', {'active': 'true'})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(len(r.data) > 0)
        self.assertEqual(self.client.post('/api/v1/comment-bank/', {'category': 'conduct', 'text': 'Kind'}, format='json').status_code, 403)
        self.auth(self.admin)
        self.assertEqual(self.client.post('/api/v1/comment-bank/', {'category': 'conduct', 'text': 'Kind to others'}, format='json').status_code, 201)


class ResultsApprovalTests(ApiTestBase):
    def setUp(self):
        super().setUp()
        etype = ExamType.objects.create(name='End of term', weight_pct=100)
        self.exam = Exam.objects.create(name='End of term', exam_type=etype, term=self.term, school_class=self.klass,
                                        start_date=date(2026, 12, 1), end_date=date(2026, 12, 5), status='marking')

    def test_submit_return_and_approve(self):
        self.klass.class_teacher = self.teacher; self.klass.save()
        self.auth(self.teacher)
        r = self.client.patch(f'/api/v1/exams/{self.exam.id}/', {'status': 'published'}, format='json')
        self.assertEqual(r.status_code, 403)
        r = self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'submit'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['approval_state'], 'submitted')
        self.assertEqual(self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'approve'}, format='json').status_code, 403)
        self.auth(self.admin)
        r = self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'return'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'return', 'note': 'Check Maths'}, format='json')
        self.assertEqual(r.data['approval_state'], 'returned')
        r = self.client.post(f'/api/v1/exams/{self.exam.id}/approval/', {'action': 'approve'}, format='json')
        self.assertEqual(r.data['status'], 'published')
        self.assertEqual(r.data['approval_state'], 'approved')


class DebtorsStatementExportTests(ApiTestBase):
    def test_debtors_statement_and_exports(self):
        FeeDiscount.objects.create(student=self.student, name='Staff child', kind='fixed', value=Decimal('100'))
        Payment.objects.create(invoice=self.invoice, amount=Decimal('300'), method='cash', status='completed')
        self.invoice.recompute_totals()
        self.auth(self.admin)
        r = self.client.get('/api/v1/billing/debtors/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['count'], 1)
        self.assertEqual(Decimal(str(r.data['rows'][0]['owing'])), self.invoice.balance)
        r = self.client.get(f'/api/v1/students/{self.student.id}/statement/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Decimal(str(r.data['balance'])), self.invoice.balance)
        for kind in ('students', 'debtors', 'scholarships', 'payments'):
            for fmt, ctype in (('xlsx', 'spreadsheetml'), ('pdf', 'pdf')):
                f = self.client.get(f'/api/v1/exports/{kind}/', {'file': fmt})
                self.assertEqual(f.status_code, 200, (kind, fmt))
                self.assertIn(ctype, f['Content-Type'])
        self.auth(self.teacher)
        self.assertEqual(self.client.get('/api/v1/billing/debtors/').status_code, 403)

    def test_payment_edit_and_delete_recompute_and_audit(self):
        p = Payment.objects.create(invoice=self.invoice, amount=Decimal('300'), method='cash', status='completed')
        self.invoice.recompute_totals()
        self.auth(self.admin)
        r = self.client.patch(f'/api/v1/payments/{p.id}/', {'amount': '400.00'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('400'))
        self.assertEqual(self.client.delete(f'/api/v1/payments/{p.id}/').status_code, 204)
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.amount_paid, Decimal('0'))
        self.assertTrue(AuditLog.objects.filter(action='payment.update').exists())
        self.assertTrue(AuditLog.objects.filter(action='payment.delete').exists())


class StaffManagementTests(ApiTestBase):
    def test_add_edit_assign_and_delete_staff(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/staff/', {'full_name': 'Yaw Boateng', 'email': 'yaw@test.edu.gh', 'role': 'teacher',
                                                'job_title': 'Science teacher', 'password': 'Strong-pass-2026'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        sid = r.data['id']
        user = User.objects.get(email='yaw@test.edu.gh')
        self.assertTrue(user.check_password('Strong-pass-2026'))
        r = self.client.patch(f'/api/v1/staff/{sid}/', {'phone': '0244111222', 'job_title': 'Head of Science'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        subj = Subject.objects.create(name='Integrated Science', code='SCI')
        r = self.client.put(f'/api/v1/staff/{sid}/assignments/', {'class_teacher_of': [self.klass_b.id],
                            'loads': [{'school_class': self.klass.id, 'subject': subj.id, 'periods_per_week': 5}]}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['class_teacher_of'], [self.klass_b.id])
        self.assertEqual(len(r.data['loads']), 1)
        # an admin cannot hand out the super admin role
        r = self.client.patch(f'/api/v1/staff/{sid}/', {'role': 'superadmin'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.delete(f'/api/v1/staff/{sid}/').status_code, 204)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        self.klass_b.refresh_from_db()
        self.assertIsNone(self.klass_b.class_teacher_id)


class NoticeAudienceAndEnquiryTests(ApiTestBase):
    def test_students_only_and_parents_only_notices(self):
        from news.models import Announcement
        from django.utils import timezone
        for vis in ('guardians', 'students', 'staff'):
            Announcement.objects.create(title=f'For {vis}', body='x', visibility=vis, status='published',
                                        published_at=timezone.now())
        self.auth(self.parent)
        r = self.client.get('/api/v1/announcements/')
        titles = {a['title'] for a in (r.data['results'] if isinstance(r.data, dict) else r.data)}
        self.assertIn('For guardians', titles)
        self.assertNotIn('For students', titles)
        self.assertNotIn('For staff', titles)

    def test_enquiry_date_filter(self):
        from enquiries.models import Enquiry
        from django.utils import timezone
        old = Enquiry.objects.create(student_name='Old', parent_name='P', phone='0244000000')
        Enquiry.objects.filter(pk=old.pk).update(created_at=timezone.now() - timezone.timedelta(days=40))
        Enquiry.objects.create(student_name='New', parent_name='P', phone='0244000001')
        self.auth(self.admin)
        since = (date.today() - __import__('datetime').timedelta(days=7)).isoformat()
        r = self.client.get('/api/v1/enquiries/', {'date_from': since})
        names = {e['student_name'] for e in (r.data['results'] if isinstance(r.data, dict) else r.data)}
        self.assertEqual(names, {'New'})


class SmsUsageAndAiTests(ApiTestBase):
    def test_sms_usage_counts_units(self):
        SmsMessage.objects.create(phone='0244000111', body='x' * 200, status='sent')
        SmsMessage.objects.create(phone='0244000112', body='short', status='failed')
        self.auth(self.admin)
        r = self.client.get('/api/v1/messaging/usage/')
        self.assertEqual(r.status_code, 200)
        allp = next(p for p in r.data['periods'] if p['key'] == 'all')
        self.assertEqual(allp['units'], 3)
        self.assertEqual(allp['failed'], 1)

    def test_ai_answers_debtors_fees_and_how_to(self):
        from api.views.ai import brain
        self.invoice.status = 'overdue'; self.invoice.save()
        FeeDiscount.objects.create(student=self.student, name='Bursary', kind='fixed', value=Decimal('100'))
        apply_discounts_to_invoice(self.invoice)
        self.invoice.refresh_from_db()
        a = brain('who owes fees', self.admin)
        self.assertIn('Ama Mensah', a)
        a = brain('fees outstanding', self.admin)
        self.assertIn('Fees outstanding', a)
        self.assertIn(f'{self.invoice.balance:,.2f}', a)
        self.assertIn('Add staff', brain('how do I add a staff member', self.admin))
        self.assertIn('restricted', brain('who owes fees', self.teacher).lower())


class RequestHardeningTests(ApiTestBase):
    """Found by the HawkScan DAST scan: a JSON body that is not an object
    crashed many endpoints with a 500, and no response carried a CSP."""

    def test_non_object_json_body_is_a_400_not_a_crash(self):
        self.grant('admin', 'settings')
        self.auth(self.admin)
        for url in ('/api/v1/auth/login/', '/api/v1/billing/momo/', '/api/v1/system/backups/',
                    '/api/v1/attendance/register/'):
            for body in ('"John Doe"', '42', '[1, 2]', 'null'):
                r = self.client.post(url, body, content_type='application/json')
                self.assertEqual(r.status_code, 400, (url, body, r.status_code))

    def test_object_json_body_still_works(self):
        r = self.client.post('/api/v1/auth/login/', {'email': 'admin@test.edu.gh', 'password': 'pass12345'},
                             format='json')
        self.assertEqual(r.status_code, 200)

    def test_api_and_admin_responses_carry_a_content_security_policy(self):
        r = self.client.get('/api/v1/auth/me/')
        self.assertIn("default-src 'none'", r['Content-Security-Policy'])
        r = self.client.get('/admin/login/')
        self.assertIn("default-src 'self'", r['Content-Security-Policy'])


import tempfile as _tempfile


@override_settings(MEDIA_ROOT=_tempfile.mkdtemp(prefix='nisdas-test-media-'))
class StudentInformationTests(ApiTestBase):
    """Fuller profile, photo, year-end rollover, ID cards and the behaviour log."""

    def setUp(self):
        super().setUp()
        self.klass.order = 1; self.klass.save()
        self.klass_b.order = 2; self.klass_b.save()
        self.top = SchoolClass.objects.create(program=self.program, name='JHS 3', order=9)
        self.kofi = Student.objects.create(admission_no='NIS/2026/0002', full_name='Kofi Boateng',
                                           gender='M', school_class=self.klass)

    def _png(self):
        from io import BytesIO
        from PIL import Image
        buf = BytesIO(); Image.new('RGB', (300, 300), (20, 40, 90)).save(buf, 'PNG')
        return SimpleUploadedFile('me.png', buf.getvalue(), content_type='image/png')

    def test_profile_fields_and_ghana_card_check(self):
        self.auth(self.admin)
        url = f'/api/v1/students/{self.student.id}/'
        r = self.client.patch(url, {'ghana_card_no': '12345'}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.client.patch(url, {'ghana_card_no': 'gha-123456789-0', 'hometown': 'Kumasi', 'region': 'Ashanti',
                                    'nhis_no': 'NH123', 'emergency_contact_phone': '0244111222',
                                    'previous_school': 'Ridge Prep'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['ghana_card_no'], 'GHA-123456789-0')
        self.assertNotIn('photo', r.data)
        self.assertFalse(r.data['has_photo'])

    def test_photo_upload_is_resized_and_served_with_permission(self):
        self.auth(self.admin)
        url = f'/api/v1/students/{self.student.id}/photo/'
        r = self.client.post(url, {'photo': SimpleUploadedFile('x.txt', b'not an image')}, format='multipart')
        self.assertEqual(r.status_code, 400)
        r = self.client.post(url, {'photo': self._png()}, format='multipart')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.get(url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/jpeg')
        self.auth(self.parent)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.auth(self.teacher)   # not this class's teacher
        self.assertEqual(self.client.get(url).status_code, 404)
        self.auth(self.admin)
        self.assertEqual(self.client.delete(url).status_code, 204)
        self.student.refresh_from_db()
        self.assertFalse(self.student.photo)

    def test_rollover_preview_suggests_next_class_and_report_decision(self):
        from results.models import ReportRemark
        et = ExamType.objects.get_or_create(name='End of term')[0]
        exam = Exam.objects.create(name='T3', exam_type=et, term=self.term, school_class=self.klass,
                                   start_date=date(2026, 12, 1), end_date=date(2026, 12, 5))
        ReportRemark.objects.create(exam=exam, student=self.kofi, promotion='repeat')
        self.auth(self.admin)
        r = self.client.get('/api/v1/students/rollover/', {'class': self.klass.id})
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['next_class']['id'], self.klass_b.id)
        sug = {s['id']: s['suggested'] for s in r.data['students']}
        self.assertEqual(sug[self.student.id], 'promote')
        self.assertEqual(sug[self.kofi.id], 'repeat')
        r = self.client.get('/api/v1/students/rollover/', {'class': self.top.id})
        self.assertTrue(r.data['is_top_class'])

    def test_rollover_moves_pupils_once_and_keeps_history(self):
        self.auth(self.teacher)
        self.assertEqual(self.client.post('/api/v1/students/rollover/', {}, format='json').status_code, 403)
        self.auth(self.admin)
        body = {'school_class': self.klass.id, 'to_class': self.klass_b.id,
                'decisions': {str(self.student.id): 'promote', str(self.kofi.id): 'repeat'}}
        r = self.client.post('/api/v1/students/rollover/', body, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['counts']['promote'], 1)
        self.student.refresh_from_db(); self.kofi.refresh_from_db()
        self.assertEqual(self.student.school_class_id, self.klass_b.id)
        self.assertEqual(self.kofi.school_class_id, self.klass.id)
        # Rolling JHS 1B over the same year must not move Ama a second time.
        r = self.client.post('/api/v1/students/rollover/', {
            'school_class': self.klass_b.id, 'to_class': self.top.id,
            'decisions': {str(self.student.id): 'promote'}}, format='json')
        self.assertEqual(r.data['skipped'], ['Ama Mensah'])
        self.student.refresh_from_db()
        self.assertEqual(self.student.school_class_id, self.klass_b.id)
        h = self.client.get(f'/api/v1/students/{self.student.id}/history/').data
        self.assertEqual(h['history'][0]['class_name'], 'JHS 1A')
        self.assertEqual(h['history'][0]['next_class_name'], 'JHS 1B')
        self.assertTrue(AuditLog.objects.filter(action='student.rollover').exists())

    def test_rollover_graduates_top_class_and_validates(self):
        self.kofi.school_class = self.top; self.kofi.save()
        self.auth(self.admin)
        r = self.client.post('/api/v1/students/rollover/', {
            'school_class': self.top.id, 'decisions': {str(self.kofi.id): 'promote'}}, format='json')
        self.assertEqual(r.status_code, 400)   # promote needs a class to move to
        r = self.client.post('/api/v1/students/rollover/', {
            'school_class': self.top.id, 'decisions': {str(self.student.id): 'graduate'}}, format='json')
        self.assertEqual(r.status_code, 400)   # Ama is not in JHS 3
        r = self.client.post('/api/v1/students/rollover/', {
            'school_class': self.top.id, 'decisions': {str(self.kofi.id): 'graduate'}}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.kofi.refresh_from_db()
        self.assertEqual(self.kofi.stage, 'graduated')
        self.assertFalse(self.kofi.is_active)
        self.assertIsNotNone(self.kofi.leaving_date)

    def test_id_cards_pdf_for_class_and_pupil(self):
        self.auth(self.admin)
        self.client.post(f'/api/v1/students/{self.student.id}/photo/', {'photo': self._png()}, format='multipart')
        r = self.client.get('/api/v1/students/id-cards/', {'class': self.klass.id})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'application/pdf')
        self.assertTrue(r.content.startswith(b'%PDF'))
        r = self.client.get('/api/v1/students/id-cards/', {'student': self.kofi.id})
        self.assertIn('id-card-NIS-2026-0002', r['Content-Disposition'])
        self.assertEqual(self.client.get('/api/v1/students/id-cards/').status_code, 400)
        self.auth(self.parent)
        self.assertEqual(self.client.get('/api/v1/students/id-cards/', {'class': self.klass.id}).status_code, 403)

    def test_discipline_log_scoped_and_signed(self):
        self.auth(self.admin)
        r = self.client.post('/api/v1/discipline/', {
            'student': self.student.id, 'kind': 'incident', 'category': 'lateness',
            'description': 'Came in at 8:40', 'action': 'warning', 'points': 2}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['points'], -2)
        r = self.client.post('/api/v1/discipline/', {
            'student': self.student.id, 'kind': 'merit', 'category': 'leadership',
            'description': 'Led the class clean-up', 'points': 3}, format='json')
        self.assertEqual(r.data['points'], 3)
        h = self.client.get(f'/api/v1/students/{self.student.id}/history/').data
        self.assertEqual(h['behaviour'], {'incidents': 1, 'merits': 1, 'points': 1})
        # A teacher who doesn't teach JHS 1A can neither see nor record for Ama.
        self.auth(self.teacher)
        self.assertEqual(len(self.client.get('/api/v1/discipline/').data['results']
                             if isinstance(self.client.get('/api/v1/discipline/').data, dict)
                             else self.client.get('/api/v1/discipline/').data), 0)
        r = self.client.post('/api/v1/discipline/', {
            'student': self.student.id, 'category': 'uniform', 'description': 'No tie'}, format='json')
        self.assertEqual(r.status_code, 403)
        self.klass.class_teacher = self.teacher; self.klass.save()
        r = self.client.post('/api/v1/discipline/', {
            'student': self.student.id, 'category': 'uniform', 'description': 'No tie'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.auth(self.parent)
        self.assertEqual(self.client.get('/api/v1/discipline/').status_code, 403)
