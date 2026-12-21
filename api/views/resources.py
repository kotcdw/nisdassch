"""CRUD ViewSets for every main resource. Used by the DefaultRouter in urls.py."""
from rest_framework import viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Q, Avg, Count, Prefetch
from django.utils import timezone

from api.serializers.school import (
    SchoolProfileSerializer, CampusSerializer, AcademicYearSerializer, TermSerializer,
    ProgramSerializer, SchoolClassSerializer, GradeTypeSerializer, GradeScaleSerializer
)
from api.serializers.students import StudentSerializer, StudentListSerializer, GuardianSerializer
from api.serializers.billing import FeeDiscountSerializer, FeeItemSerializer, InvoiceSerializer, PaymentSerializer
from api.serializers.exams import ExamTypeSerializer, ExamSerializer, ExamPaperSerializer, ScoreSerializer
from api.serializers.timetable import SubjectSerializer, PeriodSerializer, LessonSerializer
from api.serializers.attendance import AttendanceSessionSerializer, AttendanceRecordSerializer
from api.serializers.homework import AssignmentSerializer, SubmissionSerializer, QuizSerializer, QuizAttemptSerializer
from api.serializers.news import AnnouncementSerializer
from api.serializers.calendarx import EventSerializer
from api.serializers.messaging import SmsTemplateSerializer, SmsCampaignSerializer, SmsMessageSerializer, NotificationSerializer, EmailLogSerializer
from api.serializers.results import ReportRemarkSerializer
from api.serializers.enquiries import EnquirySerializer, EnquiryDocumentSerializer, VisitorLogSerializer
from api.serializers.hr import DepartmentSerializer, StaffProfileSerializer, LeaveRequestSerializer, PayrollRunSerializer, PayslipSerializer
from api.serializers.ai import ConversationSerializer, MessageSerializer, LessonPlanSerializer
from api.serializers.operations import (
    LibraryBookSerializer, InventoryItemSerializer,
    LibraryLoanSerializer, StockMovementSerializer,
    TransportRouteSerializer, TransportAssignmentSerializer,
    BoardingHouseSerializer, BoardingAllocationSerializer,
)
from api.serializers.auth import UserSerializer
from api.permissions import (
    IsSchoolAdmin, CanSeeFees, CanSeeAcademics, CanManageStaff,
    CanSendMessages, StaffReadAdminWrite, StudentPermission,
    AuthenticatedReadAdminWrite,
)
from api.scoping import can_use_class, require_class, require_unpublished
from api.scoping import (
    scope_classes, scope_by_class, scope_students, request_campus_id,
    filter_campus_students, filter_campus_classes, filter_campus_staff,
)

from schoolsettings.models import Campus, SchoolProfile, AcademicYear, Term, Program, SchoolClass, GradeType, GradeScale
from students.models import Student, Guardian
from billing.models import FeeDiscount, FeeItem, Invoice, Payment
from exams.models import ExamType, Exam, ExamPaper, Score
from timetable.models import Subject, Period, Lesson
from attendance.models import Session as AttSession, Record as AttRecord
from homework.models import Assignment, Quiz, QuizAttempt, Submission
from news.models import Announcement
from calendarx.models import Event
from messaging.models import SmsTemplate, SmsCampaign, SmsMessage, Notification, EmailLog
from results.models import ReportRemark, CommentTemplate
from enquiries.models import Enquiry, EnquiryDocument, VisitorLog
from enquiries.services import enroll_enquiry
from hr.models import Department, StaffProfile, LeaveRequest, PayrollRun, Payslip
from operations.models import (
    LibraryBook, InventoryItem,
    LibraryLoan, StockMovement,
    TransportRoute, TransportAssignment, BoardingHouse, BoardingAllocation,
)
from ai_assistant.models import Conversation, Message, LessonPlan
from accounts.models import User


# -------- School settings --------
class SchoolProfileViewSet(viewsets.ModelViewSet):
    queryset = SchoolProfile.objects.all()
    serializer_class = SchoolProfileSerializer
    permission_classes = [StaffReadAdminWrite]


class CampusViewSet(viewsets.ModelViewSet):
    queryset = Campus.objects.all()
    serializer_class = CampusSerializer
    permission_classes = [StaffReadAdminWrite]


def _refuse_delete(why):
    from rest_framework.exceptions import ValidationError
    raise ValidationError({'detail': why})


def _term_in_use(term_ids):
    from billing.models import Invoice
    from exams.models import Exam
    from attendance.models import Session as AttendanceSession
    return (Invoice.objects.filter(term_id__in=term_ids).exists() or Exam.objects.filter(term_id__in=term_ids).exists()
            or AttendanceSession.objects.filter(term_id__in=term_ids).exists())


def _class_in_use(class_ids):
    from exams.models import Exam
    from homework.models import Assignment
    return (Student.objects.filter(school_class_id__in=class_ids).exists() or Exam.objects.filter(school_class_id__in=class_ids).exists()
            or Assignment.objects.filter(school_class_id__in=class_ids).exists())


class AcademicYearViewSet(viewsets.ModelViewSet):
    queryset = AcademicYear.objects.all().order_by('-start_date')
    serializer_class = AcademicYearSerializer
    permission_classes = [StaffReadAdminWrite]

    def perform_destroy(self, instance):
        if instance.is_current:
            _refuse_delete('This is the current academic year. Make another year current first.')
        if _term_in_use(list(instance.terms.values_list('id', flat=True))):
            _refuse_delete('This year has invoices, exams or attendance recorded against its terms, so it cannot be deleted.')
        instance.delete()


class TermViewSet(viewsets.ModelViewSet):
    queryset = Term.objects.select_related('academic_year').all()
    serializer_class = TermSerializer
    permission_classes = [StaffReadAdminWrite]

    def perform_destroy(self, instance):
        if instance.is_current:
            _refuse_delete('This is the current term. Make another term current first.')
        if _term_in_use([instance.id]):
            _refuse_delete('This term has invoices, exams or attendance recorded, so it cannot be deleted.')
        instance.delete()


class ProgramViewSet(viewsets.ModelViewSet):
    queryset = Program.objects.all().order_by('level')
    serializer_class = ProgramSerializer
    permission_classes = [StaffReadAdminWrite]

    def perform_destroy(self, instance):
        if _class_in_use(list(instance.classes.values_list('id', flat=True))):
            _refuse_delete('Classes in this program still have students, exams or homework. Move or remove them first, or untick Active instead.')
        instance.delete()


class SchoolClassViewSet(viewsets.ModelViewSet):
    queryset = SchoolClass.objects.select_related('program', 'campus').all()
    serializer_class = SchoolClassSerializer
    permission_classes = [StaffReadAdminWrite]

    def get_queryset(self):
        qs = scope_classes(super().get_queryset(), self.request.user)
        return filter_campus_classes(qs, self.request)

    def perform_destroy(self, instance):
        if _class_in_use([instance.id]):
            _refuse_delete('This class still has students, exams or homework. Move them first, or untick Active instead.')
        instance.delete()


class GradeTypeViewSet(viewsets.ModelViewSet):
    queryset = GradeType.objects.all().order_by('-min_score')
    serializer_class = GradeTypeSerializer
    permission_classes = [StaffReadAdminWrite]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        scale = self.request.query_params.get('scale')
        if scale == 'default':
            qs = qs.filter(scale__isnull=True)
        elif scale:
            qs = qs.filter(scale_id=scale)
        return qs


class GradeScaleViewSet(viewsets.ModelViewSet):
    """Named grading scales; classes are assigned to one with PATCH {classes: [ids]}."""
    queryset = GradeScale.objects.all()
    serializer_class = GradeScaleSerializer
    permission_classes = [StaffReadAdminWrite]
    pagination_class = None

    def _assign(self, scale):
        ids = self.request.data.get('classes')
        if ids is None:
            return
        ids = [int(i) for i in ids]
        SchoolClass.objects.filter(grade_scale=scale).exclude(id__in=ids).update(grade_scale=None)
        SchoolClass.objects.filter(id__in=ids).update(grade_scale=scale)

    def perform_create(self, serializer):
        scale = serializer.save()
        self._assign(scale)
        if self.request.data.get('copy_default'):
            for g in GradeType.objects.filter(scale__isnull=True):
                GradeType.objects.create(scale=scale, name=g.name, min_score=g.min_score, max_score=g.max_score,
                                         remark=g.remark, gpa=g.gpa, is_pass=g.is_pass)

    def perform_update(self, serializer):
        self._assign(serializer.save())


# -------- Users --------
class UserViewSet(viewsets.ReadOnlyModelViewSet):
    """Staff/user list for pickers (e.g. the timetable's teacher list).

    Read-only: accounts are created, changed and removed only through the
    Super Administrator's /users/manage/ endpoints. A writable version let a
    head or administrator change the Super Administrator's email or phone (and
    then sign in with an SMS code sent to that phone) or delete accounts.
    """
    queryset = User.objects.all().order_by('full_name')
    serializer_class = UserSerializer
    permission_classes = [IsSchoolAdmin]


# -------- Students --------
class StudentViewSet(viewsets.ModelViewSet):
    queryset = Student.objects.select_related('school_class__program').prefetch_related('guardians').all()
    permission_classes = [StudentPermission]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['full_name', 'admission_no']
    ordering_fields = ['full_name', 'admission_no', 'admission_date']

    def get_serializer_class(self):
        if self.action == 'list':
            return StudentListSerializer
        return StudentSerializer

    def get_queryset(self):
        qs = scope_students(super().get_queryset(), self.request.user)
        p = self.request.query_params
        if p.get('class'):
            qs = qs.filter(school_class_id=p['class'])
        if p.get('program'):
            qs = qs.filter(school_class__program_id=p['program'])
        if p.get('stage'):
            qs = qs.filter(stage=p['stage'])
        if p.get('active') == 'true':
            qs = qs.filter(is_active=True)
        return filter_campus_students(qs, self.request)

    def perform_create(self, serializer):
        campus_id = request_campus_id(self.request)
        student = serializer.instance
        extra = {}
        if not serializer.validated_data.get('campus') and campus_id:
            extra['campus_id'] = campus_id
        if not serializer.validated_data.get('campus') and serializer.validated_data.get('school_class'):
            cls_campus = serializer.validated_data['school_class'].campus_id
            if cls_campus:
                extra['campus_id'] = cls_campus
        if not serializer.validated_data.get('admission_no'):
            from api.views.imports import _next_admission_no
            extra['admission_no'] = _next_admission_no()
        serializer.save(**extra)

    def perform_destroy(self, instance):
        if instance.invoices.exists():
            _refuse_delete(f'{instance.full_name} has fee records, so the record cannot be deleted. '
                           'Set the stage to Withdrawn or Graduated instead; the fee history is kept.')
        from accounts.audit import log_audit
        log_audit(self.request.user, 'student.delete', entity='Student', object_id=instance.id,
                  summary=f'Deleted student {instance.full_name} ({instance.admission_no})')
        instance.delete()


class GuardianViewSet(viewsets.ModelViewSet):
    queryset = Guardian.objects.all()
    serializer_class = GuardianSerializer
    permission_classes = [StudentPermission]

    def get_queryset(self):
        qs = scope_students(super().get_queryset(), self.request.user, field='student__school_class')
        cid = request_campus_id(self.request)
        if cid:
            qs = qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
        return qs


# -------- Billing --------
class AdminWriteFeesPerm(CanSeeFees):
    """Fees staff read; only the head/administrators write."""

    def has_permission(self, request, view):
        from rest_framework.permissions import SAFE_METHODS
        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or bool(getattr(request.user, 'is_school_admin', False))


class FeeItemViewSet(viewsets.ModelViewSet):
    queryset = FeeItem.objects.all()
    serializer_class = FeeItemSerializer
    permission_classes = [CanSeeFees]


class FeeDiscountViewSet(viewsets.ModelViewSet):
    """Discounts and waivers reduce what a family owes, so the fees staff can see
    them but only the head or an administrator grants, changes or removes them."""
    queryset = FeeDiscount.objects.select_related('student', 'term').all()
    serializer_class = FeeDiscountSerializer
    permission_classes = [AdminWriteFeesPerm]

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class InvoiceViewSet(viewsets.ModelViewSet):
    queryset = Invoice.objects.select_related('student', 'term').prefetch_related(
        'lines__fee_item', 'payments').all()
    serializer_class = InvoiceSerializer
    permission_classes = [CanSeeFees]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['number', 'student__full_name', 'student__admission_no']

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('term'):
            qs = qs.filter(term_id=p['term'])
        if p.get('student'):
            qs = qs.filter(student_id=p['student'])
        cid = request_campus_id(self.request)
        if cid:
            qs = qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['detail'] = self.action == 'retrieve'
        return ctx

    def perform_update(self, serializer):
        serializer.save()
        serializer.instance.recompute_totals()

    def perform_destroy(self, instance):
        from rest_framework.exceptions import ValidationError as DRFValidationError
        if instance.payments.exists():
            raise DRFValidationError({'detail': 'Payments are recorded on this bill. Cancel it instead, after refunding.'})
        instance.delete()


def _payment_open(*dates):
    from django.core.exceptions import ValidationError as DjangoValidationError
    from rest_framework.exceptions import ValidationError as DRFValidationError
    from finance.ledger import check_open
    try:
        check_open(*dates)
    except DjangoValidationError as e:
        raise DRFValidationError({'detail': e.messages[0]})


class PaymentViewSet(viewsets.ModelViewSet):
    queryset = Payment.objects.select_related('invoice__student').all()
    serializer_class = PaymentSerializer
    permission_classes = [CanSeeFees]

    def get_queryset(self):
        qs = super().get_queryset()
        cid = request_campus_id(self.request)
        if cid:
            qs = qs.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))
        return qs

    # keep invoice totals/status in step with any payment change
    def perform_create(self, serializer):
        _payment_open(serializer.validated_data.get('paid_at') or timezone.now())
        p = serializer.save(received_by=self.request.user); p.invoice.recompute_totals()

    # Fields that change the money on an issued receipt. Once a payment is completed
    # only the head or an administrator can change these or delete it; the cashier
    # can still fix the reference or notes.
    MONEY_FIELDS = ('amount', 'method', 'status', 'paid_at', 'invoice')

    def _guard(self, instance, data=None):
        from rest_framework.exceptions import PermissionDenied
        if self.request.user.is_school_admin or instance.status != 'completed':
            return
        if data is None or any(f in data and data[f] != getattr(instance, f) for f in self.MONEY_FIELDS):
            raise PermissionDenied('This receipt has been issued. Ask the head or an administrator to change or '
                                   'delete it, or refund it.')

    def perform_update(self, serializer):
        from accounts.audit import log_audit
        self._guard(serializer.instance, serializer.validated_data)
        _payment_open(serializer.instance.paid_at, serializer.validated_data.get('paid_at'))
        if serializer.instance.refunds.exists() and 'amount' in serializer.validated_data \
                and serializer.validated_data['amount'] < serializer.instance.refunded:
            from rest_framework.exceptions import ValidationError as DRFValidationError
            raise DRFValidationError({'detail': 'The amount cannot be less than what was already refunded.'})
        before = {f: str(getattr(serializer.instance, f)) for f in ('amount', 'method', 'reference', 'status', 'paid_at')}
        p = serializer.save(); p.invoice.recompute_totals()
        after = {f: str(getattr(p, f)) for f in before}
        changed = {f: [before[f], after[f]] for f in before if before[f] != after[f]}
        log_audit(self.request.user, 'payment.update', entity='Payment', object_id=p.id,
                  summary=f'Edited payment on {p.invoice.number}', details=changed)

    def perform_destroy(self, instance):
        from accounts.audit import log_audit
        self._guard(instance)
        _payment_open(instance.paid_at)
        if instance.refunds.exists():
            from rest_framework.exceptions import ValidationError as DRFValidationError
            raise DRFValidationError({'detail': 'This payment has refunds. It cannot be deleted.'})
        if instance.method == 'credit':
            from billing.models import CreditEntry
            CreditEntry.objects.filter(payment=instance, kind='applied').delete()
        inv = instance.invoice
        log_audit(self.request.user, 'payment.delete', entity='Payment', object_id=instance.id,
                  summary=f'Deleted payment of {instance.amount} on {inv.number}')
        instance.delete(); inv.recompute_totals()


# -------- Exams --------
class ExamTypeViewSet(viewsets.ModelViewSet):
    queryset = ExamType.objects.all()
    serializer_class = ExamTypeSerializer
    permission_classes = [CanSeeAcademics]


class ExamViewSet(viewsets.ModelViewSet):
    queryset = Exam.objects.select_related('exam_type', 'term', 'school_class').prefetch_related(
        Prefetch('papers', queryset=ExamPaper.objects.select_related('subject').annotate(
            _scores_entered=Count('scores', filter=Q(scores__raw_score__isnull=False)),
            _average=Avg('scores__raw_score', filter=Q(scores__raw_score__isnull=False, scores__absent=False)),
        ))).all()
    serializer_class = ExamSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs

    def perform_create(self, serializer):
        from rest_framework.exceptions import PermissionDenied
        user = self.request.user
        cls = serializer.validated_data.get('school_class')
        require_class(user, cls.id if cls else None, cls.name if cls else 'that class')
        extra = {'created_by': user}
        if serializer.validated_data.get('status') == 'published':
            if not user.is_school_admin:
                raise PermissionDenied('Results are published when the head approves them. '
                                       'Create the exam, enter marks, then use "Submit for approval".')
            extra.update(approved_at=timezone.now(), approved_by=user)
        serializer.save(**extra)

    def perform_destroy(self, instance):
        from rest_framework.exceptions import PermissionDenied
        if instance.status == 'published' and not self.request.user.is_school_admin:
            raise PermissionDenied('Published results can only be removed by the head or an administrator.')
        require_class(self.request.user, instance.school_class_id)
        instance.delete()

    def perform_update(self, serializer):
        from rest_framework.exceptions import PermissionDenied
        user = self.request.user
        old_status = serializer.instance.status if serializer.instance else None
        new_status = serializer.validated_data.get('status', old_status)
        if not user.is_school_admin:
            if old_status == 'published':
                raise PermissionDenied('These results are approved and published. Only the head can send them back.')
            if new_status == 'published':
                raise PermissionDenied('Results are published when the head approves them. '
                                       'Use "Submit for approval" instead.')
            cls = serializer.validated_data.get('school_class')
            if cls is not None:
                require_class(user, cls.id, cls.name)
        extra = {}
        if new_status == 'published' and old_status != 'published':
            extra = {'approved_at': timezone.now(), 'approved_by': self.request.user, 'approval_note': ''}
        exam = serializer.save(**extra)
        if old_status != 'published' and exam.status == 'published':
            _notify_published(exam)

    @action(detail=True, methods=['post'])
    def approval(self, request, pk=None):
        """POST {action: submit|approve|return, note?}

        submit  → a teacher hands the marks to the head (status becomes Marking).
        approve → the head approves; the results are published to families.
        return  → the head sends them back with a note.
        """
        from accounts.audit import log_audit
        exam = self.get_object()
        act = request.data.get('action')
        note = (request.data.get('note') or '').strip()[:240]
        user = request.user
        if act == 'submit':
            if exam.status == 'published':
                return Response({'detail': 'These results are already published.'}, status=400)
            exam.submitted_at = timezone.now(); exam.submitted_by = user
            exam.approval_note = ''
            if exam.status in ('planned', 'in_progress'):
                exam.status = 'marking'
            exam.save()
            log_audit(user, 'exam.submit', entity='Exam', object_id=exam.id, summary=f'Submitted {exam} for approval')
            try:
                from api.notifications import notify_results_submitted
                notify_results_submitted(exam)
            except Exception:
                pass
        elif act in ('approve', 'return'):
            if not user.is_school_admin:
                return Response({'detail': 'Only the head or an administrator can approve results.'}, status=403)
            if act == 'approve':
                was = exam.status
                exam.status = 'published'; exam.approved_at = timezone.now(); exam.approved_by = user
                exam.approval_note = note
                exam.save()
                log_audit(user, 'exam.approve', entity='Exam', object_id=exam.id, summary=f'Approved and published {exam}')
                if was != 'published':
                    _notify_published(exam)
            else:
                if not note:
                    return Response({'detail': 'Say what needs fixing so the teacher knows.'}, status=400)
                exam.submitted_at = None; exam.approved_at = None; exam.approved_by = None
                exam.approval_note = note
                if exam.status == 'published':
                    exam.status = 'marking'
                exam.save()
                log_audit(user, 'exam.return', entity='Exam', object_id=exam.id, summary=f'Sent {exam} back: {note}')
        else:
            return Response({'detail': 'Unknown action.'}, status=400)
        return Response(self.get_serializer(exam).data)


def _notify_published(exam):
    from api.notifications import notify_exam_published
    try:
        notify_exam_published(exam)
    except Exception:
        pass


class ExamPaperViewSet(viewsets.ModelViewSet):
    queryset = ExamPaper.objects.select_related('exam', 'subject').all()
    serializer_class = ExamPaperSerializer
    permission_classes = [CanSeeAcademics]

    def _check(self, exam):
        require_class(self.request.user, exam.school_class_id, str(exam.school_class))
        if not self.request.user.is_school_admin:
            require_unpublished(exam)

    def perform_create(self, serializer):
        self._check(serializer.validated_data['exam'])
        serializer.save()

    def perform_update(self, serializer):
        self._check(serializer.instance.exam)
        if 'exam' in serializer.validated_data:
            self._check(serializer.validated_data['exam'])
        serializer.save()

    def perform_destroy(self, instance):
        self._check(instance.exam)
        instance.delete()

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user, field='exam__school_class')
        cid = request_campus_id(self.request)
        return qs.filter(exam__school_class__campus_id=cid) if cid else qs


class ScoreViewSet(viewsets.ModelViewSet):
    queryset = Score.objects.select_related('paper', 'student').all()
    serializer_class = ScoreSerializer
    permission_classes = [CanSeeAcademics]

    def _check(self, paper, student):
        from rest_framework.exceptions import ValidationError
        exam = paper.exam
        require_class(self.request.user, exam.school_class_id, str(exam.school_class))
        require_unpublished(exam)
        if student is not None and student.school_class_id != exam.school_class_id:
            raise ValidationError({'detail': f'{student.full_name} is not in {exam.school_class}.'})

    def perform_create(self, serializer):
        self._check(serializer.validated_data['paper'], serializer.validated_data.get('student'))
        serializer.save(graded_by=self.request.user)

    def perform_update(self, serializer):
        inst = serializer.instance
        self._check(inst.paper, None)
        self._check(serializer.validated_data.get('paper', inst.paper), serializer.validated_data.get('student', inst.student))
        serializer.save(graded_by=self.request.user)

    def perform_destroy(self, instance):
        self._check(instance.paper, None)
        instance.delete()

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user, field='paper__exam__school_class')
        p = self.request.query_params
        if p.get('paper'):
            qs = qs.filter(paper_id=p['paper'])
        if p.get('student'):
            qs = qs.filter(student_id=p['student'])
        cid = request_campus_id(self.request)
        if cid:
            qs = qs.filter(paper__exam__school_class__campus_id=cid)
        return qs


# -------- Timetable --------
class SubjectViewSet(viewsets.ModelViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer
    permission_classes = [StaffReadAdminWrite]


class PeriodViewSet(viewsets.ModelViewSet):
    queryset = Period.objects.all().order_by('position')
    serializer_class = PeriodSerializer
    permission_classes = [StaffReadAdminWrite]


class LessonViewSet(viewsets.ModelViewSet):
    queryset = Lesson.objects.select_related('subject', 'teacher', 'period', 'school_class').all()
    serializer_class = LessonSerializer
    permission_classes = [StaffReadAdminWrite]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        p = self.request.query_params
        if p.get('class'):
            qs = qs.filter(school_class_id=p['class'])
        if p.get('teacher'):
            qs = qs.filter(teacher_id=p['teacher'])
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs


# -------- Attendance --------
class AttendanceSessionViewSet(viewsets.ModelViewSet):
    queryset = AttSession.objects.select_related('school_class', 'term', 'taken_by').prefetch_related('records__student').all()
    serializer_class = AttendanceSessionSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs


class AttendanceRecordViewSet(viewsets.ModelViewSet):
    queryset = AttRecord.objects.select_related('student', 'session').all()
    serializer_class = AttendanceRecordSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user, field='session__school_class')
        cid = request_campus_id(self.request)
        return qs.filter(session__school_class__campus_id=cid) if cid else qs


# -------- Homework --------
class AssignmentViewSet(viewsets.ModelViewSet):
    queryset = Assignment.objects.select_related('subject', 'school_class', 'teacher').all()
    serializer_class = AssignmentSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs


class SubmissionViewSet(viewsets.ModelViewSet):
    queryset = Submission.objects.select_related('assignment', 'student').all()
    serializer_class = SubmissionSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user, field='assignment__school_class')
        cid = request_campus_id(self.request)
        return qs.filter(assignment__school_class__campus_id=cid) if cid else qs


class QuizViewSet(viewsets.ModelViewSet):
    queryset = Quiz.objects.select_related('subject', 'school_class').all()
    serializer_class = QuizSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user)
        cid = request_campus_id(self.request)
        return qs.filter(school_class__campus_id=cid) if cid else qs

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class QuizAttemptViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = QuizAttempt.objects.select_related('quiz', 'student').all()
    serializer_class = QuizAttemptSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        qs = scope_by_class(super().get_queryset(), self.request.user, field='quiz__school_class')
        cid = request_campus_id(self.request)
        return qs.filter(quiz__school_class__campus_id=cid) if cid else qs


# -------- News --------
class AnnouncementViewSet(viewsets.ModelViewSet):
    queryset = Announcement.objects.select_related('author').all()
    serializer_class = AnnouncementSerializer
    permission_classes = [AuthenticatedReadAdminWrite]

    def get_queryset(self):
        qs = super().get_queryset()
        user = self.request.user
        if user.is_school_admin:
            return qs
        qs = qs.filter(status='published')
        if user.role in {'teacher', 'bursar'}:
            return qs
        # Parents and students only see notices intended for them.
        return family_announcements(qs, user)


def family_announcements(qs, user):
    """Narrow announcements to the ones a parent or student should see."""
    from news.models import FAMILY_VISIBILITY
    from api.views.portal import children_for_user
    allowed = FAMILY_VISIBILITY.get(user.role, ['all', 'parents'])
    class_ids = [c for c in children_for_user(user).values_list('school_class_id', flat=True) if c]
    return qs.filter(Q(visibility__in=allowed) | Q(visibility='class', target_classes__in=class_ids)).distinct()


# -------- Calendar --------
class EventViewSet(viewsets.ModelViewSet):
    queryset = Event.objects.select_related('created_by').all()
    serializer_class = EventSerializer
    permission_classes = [AuthenticatedReadAdminWrite]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.user.is_school_admin or self.request.user.role in {'teacher', 'bursar'}:
            return qs
        return qs.filter(is_published=True)


# -------- Messaging --------
class SmsTemplateViewSet(viewsets.ModelViewSet):
    queryset = SmsTemplate.objects.all()
    serializer_class = SmsTemplateSerializer
    permission_classes = [CanSendMessages]


class SmsCampaignViewSet(viewsets.ModelViewSet):
    queryset = SmsCampaign.objects.select_related('template').all()
    serializer_class = SmsCampaignSerializer
    permission_classes = [CanSendMessages]


class SmsMessageViewSet(viewsets.ModelViewSet):
    queryset = SmsMessage.objects.all()
    serializer_class = SmsMessageSerializer
    permission_classes = [CanSendMessages]


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user).order_by('-created_at')

    @action(detail=True, methods=['post'])
    def read(self, request, pk=None):
        n = self.get_object()
        if not n.read_at:
            n.read_at = timezone.now(); n.save(update_fields=['read_at'])
        return Response(NotificationSerializer(n).data)

    @action(detail=False, methods=['post'])
    def read_all(self, request):
        Notification.objects.filter(user=request.user, read_at__isnull=True).update(read_at=timezone.now())
        return Response({'ok': True})


class EmailLogViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = EmailLog.objects.all()
    serializer_class = EmailLogSerializer
    permission_classes = [CanSendMessages]


# -------- Results --------
class ReportRemarkViewSet(viewsets.ModelViewSet):
    queryset = ReportRemark.objects.select_related('exam', 'student').all()
    serializer_class = ReportRemarkSerializer
    permission_classes = [CanSeeAcademics]


class CommentTemplateViewSet(viewsets.ModelViewSet):
    """The comment bank: academic staff read it, school admins change it."""
    queryset = CommentTemplate.objects.all()
    permission_classes = [CanSeeAcademics]
    pagination_class = None

    def get_serializer_class(self):
        from api.serializers.results import CommentTemplateSerializer
        return CommentTemplateSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('active') == 'true':
            qs = qs.filter(is_active=True)
        return qs

    def check_permissions(self, request):
        super().check_permissions(request)
        if request.method not in ('GET', 'HEAD', 'OPTIONS') and not request.user.is_school_admin:
            self.permission_denied(request, message='Only school administrators can change the comment bank.')

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


# -------- Enquiries --------
class EnquiryViewSet(viewsets.ModelViewSet):
    queryset = Enquiry.objects.select_related('assigned_to').all()
    serializer_class = EnquirySerializer
    permission_classes = [IsSchoolAdmin]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['student_name', 'parent_name', 'phone', 'email', 'desired_class', 'source']
    ordering_fields = ['created_at', 'updated_at', 'student_name', 'status']

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('source'):
            qs = qs.filter(source=p['source'])
        if p.get('date_from'):
            qs = qs.filter(created_at__date__gte=p['date_from'])
        if p.get('date_to'):
            qs = qs.filter(created_at__date__lte=p['date_to'])
        return qs

    def perform_create(self, serializer):
        enquiry = serializer.save()
        if enquiry.status == 'enrolled':
            enroll_enquiry(enquiry)

    def perform_update(self, serializer):
        enquiry = serializer.save()
        if enquiry.status == 'enrolled':
            enroll_enquiry(enquiry)


class EnquiryDocumentViewSet(viewsets.ModelViewSet):
    queryset = EnquiryDocument.objects.select_related('enquiry').all()
    serializer_class = EnquiryDocumentSerializer
    permission_classes = [IsSchoolAdmin]


class VisitorLogViewSet(viewsets.ModelViewSet):
    queryset = VisitorLog.objects.all()
    serializer_class = VisitorLogSerializer
    permission_classes = [IsSchoolAdmin]


# -------- HR --------
class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related('head').all()
    serializer_class = DepartmentSerializer
    permission_classes = [CanManageStaff]


class StaffProfileViewSet(viewsets.ModelViewSet):
    queryset = StaffProfile.objects.select_related('user', 'department', 'campus').all()
    serializer_class = StaffProfileSerializer
    permission_classes = [CanManageStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        return filter_campus_staff(qs, self.request)

    # Pay details: nobody sets their own, and every change is logged with old and new values.
    PAY_FIELDS = ('monthly_salary', 'bank_name', 'bank_account', 'ssnit_number', 'tin_number')

    def _no_self_pay(self, staff_user, data):
        from rest_framework.exceptions import PermissionDenied
        u = self.request.user
        if getattr(staff_user, 'pk', None) == u.pk and not u.is_super_admin \
                and any(f in data for f in self.PAY_FIELDS):
            raise PermissionDenied('You cannot set your own salary or bank details. Ask another administrator '
                                   'or the Super Administrator.')

    def perform_create(self, serializer):
        from accounts.audit import log_audit
        self._no_self_pay(serializer.validated_data.get('user'), serializer.validated_data)
        sp = serializer.save()
        log_audit(self.request.user, 'staff.create', entity='StaffProfile', object_id=sp.id,
                  summary=f'Added staff {sp.user.full_name} ({sp.staff_no})')

    def perform_update(self, serializer):
        from accounts.audit import log_audit
        inst = serializer.instance
        data = serializer.validated_data
        changed_pay = {f: [str(getattr(inst, f)), str(data[f])] for f in self.PAY_FIELDS
                       if f in data and data[f] != getattr(inst, f)}
        self._no_self_pay(inst.user, changed_pay)
        if getattr(data.get('user'), 'pk', None) not in (None, inst.user_id):
            self._no_self_pay(data['user'], {f: 1 for f in self.PAY_FIELDS if getattr(inst, f) not in (None, '')})
        sp = serializer.save()
        log_audit(self.request.user, 'staff.pay_details' if changed_pay else 'staff.update', entity='StaffProfile',
                  object_id=sp.id, details=changed_pay,
                  summary=f'Updated staff {sp.user.full_name}' + (f' (pay: {", ".join(changed_pay)})' if changed_pay else ''))

    def destroy(self, request, *args, **kwargs):
        """Delete a staff record. Their sign-in is switched off, not deleted.

        Staff with payslips keep their record (payroll history must stay);
        mark them as Left instead.
        """
        from accounts.audit import log_audit
        sp = self.get_object()
        if sp.payslips.exists():
            return Response({'detail': f'{sp.user.full_name} has payslips on record, so the record must stay. '
                                       'Set their status to "Exited" instead.'}, status=400)
        user = sp.user
        name = sp.user.full_name
        from schoolsettings.models import SchoolClass as _C
        from timetable.models import SubjectLoad
        _C.objects.filter(class_teacher=user).update(class_teacher=None)
        SubjectLoad.objects.filter(teacher=user).update(teacher=None)
        sp.delete()
        if user.pk != request.user.pk and not user.is_super_admin:
            user.is_active = False
            user.save(update_fields=['is_active'])
        log_audit(request.user, 'staff.delete', entity='StaffProfile', object_id=kwargs.get('pk'),
                  summary=f'Deleted staff record of {name}; sign-in switched off')
        return Response(status=204)

    @action(detail=True, methods=['get', 'put'])
    def assignments(self, request, pk=None):
        """Classes and subjects a staff member is responsible for.

        PUT {class_teacher_of: [class ids], loads: [{school_class, subject, periods_per_week}]}
        """
        from timetable.models import SubjectLoad, Subject
        sp = self.get_object()
        user = sp.user
        if request.method == 'PUT':
            cls_ids = [int(i) for i in (request.data.get('class_teacher_of') or [])]
            SchoolClass.objects.filter(class_teacher=user).exclude(id__in=cls_ids).update(class_teacher=None)
            SchoolClass.objects.filter(id__in=cls_ids).update(class_teacher=user)
            keep = []
            for l in request.data.get('loads') or []:
                if not l.get('school_class') or not l.get('subject'):
                    continue
                if not Subject.objects.filter(pk=l['subject']).exists() or not SchoolClass.objects.filter(pk=l['school_class']).exists():
                    continue
                obj, _ = SubjectLoad.objects.get_or_create(
                    school_class_id=l['school_class'], subject_id=l['subject'],
                    defaults={'periods_per_week': int(l.get('periods_per_week') or 4)})
                obj.teacher = user
                if l.get('periods_per_week'):
                    obj.periods_per_week = int(l['periods_per_week'])
                obj.save()
                keep.append(obj.id)
            SubjectLoad.objects.filter(teacher=user).exclude(id__in=keep).update(teacher=None)
            from accounts.audit import log_audit
            log_audit(request.user, 'staff.assign', entity='StaffProfile', object_id=sp.id,
                      summary=f'Assigned classes/subjects to {user.full_name}',
                      details={'class_teacher_of': cls_ids, 'loads': len(keep)})
        loads = SubjectLoad.objects.filter(teacher=user).select_related('subject', 'school_class')
        return Response({
            'class_teacher_of': list(SchoolClass.objects.filter(class_teacher=user).values_list('id', flat=True)),
            'loads': [{'id': l.id, 'school_class': l.school_class_id, 'class_name': l.school_class.name,
                       'subject': l.subject_id, 'subject_name': l.subject.name,
                       'periods_per_week': l.periods_per_week} for l in loads],
        })


class LeaveRequestViewSet(viewsets.ModelViewSet):
    queryset = LeaveRequest.objects.select_related('staff__user').all()
    serializer_class = LeaveRequestSerializer
    permission_classes = [CanManageStaff]


class PayrollRunViewSet(viewsets.ModelViewSet):
    queryset = PayrollRun.objects.all().order_by('-year', '-month')
    serializer_class = PayrollRunSerializer
    permission_classes = [CanManageStaff]


class PayslipViewSet(viewsets.ModelViewSet):
    queryset = Payslip.objects.select_related('run', 'staff__user').all()
    serializer_class = PayslipSerializer
    permission_classes = [CanManageStaff]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('run'):
            qs = qs.filter(run_id=self.request.query_params['run'])
        return qs


# -------- School operations --------
class LibraryBookViewSet(viewsets.ModelViewSet):
    queryset = LibraryBook.objects.all()
    serializer_class = LibraryBookSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['title', 'author', 'isbn', 'category']


class InventoryItemViewSet(viewsets.ModelViewSet):
    queryset = InventoryItem.objects.all()
    serializer_class = InventoryItemSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'category', 'location']


class LibraryLoanViewSet(viewsets.ModelViewSet):
    queryset = LibraryLoan.objects.select_related('book', 'student').all()
    serializer_class = LibraryLoanSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['book__title', 'student__full_name', 'student__admission_no']

    def perform_create(self, serializer):
        loan = serializer.save()
        if loan.book.available_copies > 0 and not loan.returned_on:
            loan.book.available_copies -= 1
            loan.book.save(update_fields=['available_copies'])

    @action(detail=True, methods=['post'])
    def return_book(self, request, pk=None):
        loan = self.get_object()
        if loan.returned_on:
            return Response({'detail': 'This book has already been returned.'}, status=400)
        loan.returned_on = timezone.localdate()
        fine = request.data.get('fine_amount')
        if fine not in (None, ''):
            loan.fine_amount = fine
        loan.save(update_fields=['returned_on', 'fine_amount'])
        if loan.book.available_copies < loan.book.total_copies:
            loan.book.available_copies += 1
            loan.book.save(update_fields=['available_copies'])
        return Response(LibraryLoanSerializer(loan).data)


class StockMovementViewSet(viewsets.ModelViewSet):
    queryset = StockMovement.objects.select_related('item', 'created_by').all()
    serializer_class = StockMovementSerializer
    permission_classes = [StaffReadAdminWrite]

    def perform_create(self, serializer):
        mv = serializer.save(created_by=self.request.user)
        item = mv.item
        if mv.kind == StockMovement.Kind.IN:
            item.quantity += mv.quantity
        elif mv.kind == StockMovement.Kind.OUT:
            item.quantity = max(0, item.quantity - mv.quantity)
        else:
            item.quantity = mv.quantity
        item.save(update_fields=['quantity'])


# -------- AI assistant --------
class ConversationViewSet(viewsets.ModelViewSet):
    serializer_class = ConversationSerializer

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user).prefetch_related('messages')

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class MessageViewSet(viewsets.ModelViewSet):
    queryset = Message.objects.all()
    serializer_class = MessageSerializer

    def get_queryset(self):
        return Message.objects.filter(conversation__user=self.request.user).select_related('conversation')


class LessonPlanViewSet(viewsets.ModelViewSet):
    serializer_class = LessonPlanSerializer
    permission_classes = [CanSeeAcademics]

    def get_queryset(self):
        return LessonPlan.objects.filter(teacher=self.request.user)

    def perform_create(self, serializer):
        serializer.save(teacher=self.request.user)


class TransportRouteViewSet(viewsets.ModelViewSet):
    queryset = TransportRoute.objects.all()
    serializer_class = TransportRouteSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'driver_name', 'vehicle_registration']


class TransportAssignmentViewSet(viewsets.ModelViewSet):
    queryset = TransportAssignment.objects.select_related('route', 'student').all()
    serializer_class = TransportAssignmentSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['route__name', 'student__full_name', 'student__admission_no', 'stop_name']


class BoardingHouseViewSet(viewsets.ModelViewSet):
    queryset = BoardingHouse.objects.all()
    serializer_class = BoardingHouseSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'house_master']


class BoardingAllocationViewSet(viewsets.ModelViewSet):
    queryset = BoardingAllocation.objects.select_related('house', 'student').all()
    serializer_class = BoardingAllocationSerializer
    permission_classes = [StaffReadAdminWrite]
    filter_backends = [filters.SearchFilter]
    search_fields = ['house__name', 'student__full_name', 'student__admission_no', 'bed_no']
