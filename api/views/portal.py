"""Parent / student portal endpoints — scoped access to a family's own records."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from attendance.models import Record as AttRecord
from billing.hubtel import request_momo
from billing.models import Invoice, MomoTransaction, Payment
from exams.models import Score
from homework.models import Assignment, Quiz, QuizAttempt, Submission
from news.models import Announcement
from schoolsettings.models import Term
from students.models import Guardian, Student


def _digits(value):
    return ''.join(ch for ch in (value or '') if ch.isdigit())


def children_for_user(user):
    """Students linked to this user through a guardian record (email or phone)."""
    email = (getattr(user, 'email', '') or '').strip().lower()
    phone_tail = _digits(getattr(user, 'phone', ''))[-9:]
    child_ids = set()
    for guardian in Guardian.objects.select_related('student'):
        if email and guardian.email and guardian.email.strip().lower() == email:
            child_ids.add(guardian.student_id)
            continue
        if phone_tail and guardian.phone and _digits(guardian.phone).endswith(phone_tail):
            child_ids.add(guardian.student_id)
    return (Student.objects.filter(id__in=child_ids, is_active=True)
            .select_related('school_class__program').order_by('full_name'))


class PortalChildrenView(APIView):
    """GET → term summary + each linked child's results, fees, attendance and homework."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from api.views.resources import family_announcements
        user = request.user
        term = Term.objects.filter(is_current=True).select_related('academic_year').first()
        now = timezone.now()
        date_from = term.start_date if term else (timezone.localdate() - timedelta(days=90))
        date_to = term.end_date if term else timezone.localdate()

        children = []
        for student in children_for_user(user):
            # attendance (current term, or last 90 days when no term is set)
            att_qs = AttRecord.objects.filter(student=student, session__date__range=(date_from, date_to)).select_related('session').order_by('-session__date')
            att_total = att_qs.count()
            att_present = att_qs.filter(status__in=['P', 'L']).count()
            recent_attendance = [{
                'date': r.session.date.isoformat(), 'status': r.status,
                'status_display': r.get_status_display(), 'reason': r.reason,
            } for r in att_qs[:8]]

            # published exam results
            results = []
            for sc in (Score.objects.filter(student=student, paper__exam__status='published')
                       .select_related('paper__exam', 'paper__subject')
                       .order_by('-paper__exam__start_date', 'paper__subject__name')):
                grade = sc.grade
                results.append({
                    'id': sc.id, 'exam': sc.paper.exam.name, 'exam_id': sc.paper.exam_id,
                    'subject': sc.paper.subject.name,
                    'raw_score': float(sc.raw_score) if sc.raw_score is not None else None,
                    'total_marks': sc.paper.total_marks,
                    'percentage': round(sc.percentage, 1) if sc.percentage is not None else None,
                    'grade': grade.name if grade else None,
                    'remark': grade.remark if grade else sc.remarks,
                    'is_pass': sc.is_pass, 'absent': sc.absent,
                    'date': sc.paper.exam.start_date.isoformat(),
                })

            # fees (issued/partial/paid/overdue invoices only)
            inv_qs = (Invoice.objects.filter(student=student)
                      .exclude(status__in=['draft', 'cancelled'])
                      .select_related('term__academic_year').order_by('-issue_date'))
            invoices = [{
                'id': inv.id, 'number': inv.number,
                'term': str(inv.term) if inv.term else '',
                'issue_date': inv.issue_date.isoformat() if inv.issue_date else None,
                'due_date': inv.due_date.isoformat() if inv.due_date else None,
                'total': str(inv.total_amount), 'paid': str(inv.amount_paid),
                'balance': str(inv.balance), 'status': inv.status,
                'status_display': inv.get_status_display(),
            } for inv in inv_qs[:12]]
            fee_total = sum((inv.balance for inv in inv_qs), 0)
            payments = [{
                'id': p.id, 'invoice': p.invoice.number,
                'amount': str(p.amount), 'method': p.get_method_display(),
                'reference': p.reference, 'paid_at': p.paid_at.isoformat() if p.paid_at else None,
            } for p in (Payment.objects.filter(invoice__student=student, status='completed')
                        .select_related('invoice').order_by('-paid_at')[:6])]

            # homework for the student's current class
            homework = []
            if student.school_class_id:
                for a in (Assignment.objects.filter(school_class=student.school_class, status='published')
                          .select_related('subject').order_by('due_date')[:8]):
                    sub = Submission.objects.filter(assignment=a, student=student).first()
                    homework.append({
                        'id': a.id, 'title': a.title, 'subject': a.subject.name,
                        'due_date': a.due_date.isoformat(),
                        'total_marks': a.total_marks,
                        'assignment_attachment': a.attachment.url if a.attachment else None,
                        'submission_attachment': sub.attachment.url if sub and sub.attachment else None,
                        'status': sub.status if sub else 'pending',
                        'status_display': sub.get_status_display() if sub else 'Pending',
                        'marks_awarded': str(sub.marks_awarded) if sub and sub.marks_awarded is not None else None,
                        'teacher_feedback': sub.teacher_feedback if sub else '',
                    })

            # published online quizzes for the child's class
            quizzes = []
            if student.school_class_id:
                for qz in (Quiz.objects.filter(school_class=student.school_class, is_published=True)
                           .select_related('subject').order_by('-created_at')[:10]):
                    attempt = QuizAttempt.objects.filter(quiz=qz, student=student).first()
                    quizzes.append({
                        'id': qz.id, 'title': qz.title, 'subject': qz.subject.name,
                        'duration_minutes': qz.duration_minutes, 'question_count': len(qz.questions or []),
                        'max_score': qz.max_score, 'attempted': bool(attempt),
                        'score': str(attempt.score) if attempt else None,
                    })

            # notice-board items intended for parents / everyone
            announcements = [{
                'id': a.id, 'title': a.title, 'category': a.category,
                'published_at': a.published_at.isoformat() if a.published_at else None,
            } for a in (family_announcements(Announcement.objects.filter(status='published'), user)
                        .filter(Q(published_at__isnull=True) | Q(published_at__lte=now))
                        .exclude(expires_at__lt=now).order_by('-is_pinned', '-published_at')[:5])]

            children.append({
                'id': student.id, 'full_name': student.full_name,
                'admission_no': student.admission_no,
                'class_name': student.school_class.name if student.school_class else 'No class',
                'photo': student.photo.url if student.photo else None,
                'attendance': {
                    'total_marked': att_total, 'present': att_present,
                    'present_pct': round(att_present * 100 / att_total, 1) if att_total else 0,
                    'recent': recent_attendance,
                },
                'results': results,
                'fees': {
                    'outstanding': str(fee_total),
                    'invoices': invoices,
                    'payments': payments,
                },
                'homework': homework,
                'quizzes': quizzes,
                'announcements': announcements,
            })

        return Response({
            'generated_at': now.isoformat(),
            'term': ({
                'name': term.get_name_display(), 'year': term.academic_year.name,
                'start_date': term.start_date.isoformat(), 'end_date': term.end_date.isoformat(),
            } if term else None),
            'children': children,
        })


class PortalPayView(APIView):
    """POST {invoice, phone?, amount?, provider?} → parent initiates MoMo for their own child."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        invoice_id = request.data.get('invoice') or request.data.get('invoice_id')
        inv = Invoice.objects.filter(pk=invoice_id).select_related('student').first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        if not children_for_user(request.user).filter(id=inv.student_id).exists():
            return Response({'detail': 'You can only pay invoices for your own child.'}, status=403)
        if inv.status == 'cancelled' or inv.balance <= 0:
            return Response({'detail': 'This invoice does not have an outstanding balance.'}, status=400)
        phone = (request.data.get('phone') or getattr(request.user, 'phone', '') or '').strip()
        if not phone:
            return Response({'detail': 'Enter the mobile money phone number.'}, status=400)
        amount = request.data.get('amount')
        if amount in (None, ''):
            amount = inv.balance
        try:
            amount = Decimal(str(amount))
        except Exception:
            return Response({'detail': 'Invalid amount.'}, status=400)
        if amount <= 0 or amount > inv.balance + Decimal('0.005'):
            return Response({'detail': f'Enter an amount up to GHS {inv.balance:,.2f}.'}, status=400)
        provider = request.data.get('provider') or 'mtn'
        res = request_momo(invoice=inv, phone=phone, amount=amount, provider=provider)
        if not res.get('ok'):
            return Response({'detail': res.get('response_message') or 'Could not start the mobile money payment.'}, status=502)
        mt = MomoTransaction.objects.create(
            invoice=inv, provider=provider, phone=phone, amount=amount,
            transaction_id=res['transaction_id'], hubtel_ref=res.get('hubtel_ref', ''),
            status='pending', response_code=res.get('response_code', ''),
            response_message=res.get('response_message', ''),
        )
        log_audit(request.user, 'momo.requested.portal',
                  f'Parent requested MoMo payment of GHS {amount:,.2f} for {inv.number}',
                  entity='invoice', object_id=inv.id, details={'transaction_id': mt.transaction_id})
        return Response({'ok': True, 'status': 'pending', 'transaction_id': mt.transaction_id,
                         'hubtel_ref': mt.hubtel_ref, 'invoice': inv.number,
                         'amount': str(amount), 'provider': provider})


class PortalHomeworkSubmitView(APIView):
    """POST multipart {assignment, submission_text?, attachment?} → submit homework for a linked child."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        assignment_id = request.data.get('assignment')
        assignment = Assignment.objects.filter(pk=assignment_id, status='published').first()
        if not assignment:
            return Response({'detail': 'Homework assignment not found or not published.'}, status=404)
        student_id = request.data.get('student')
        linked = children_for_user(request.user)
        student = linked.filter(pk=student_id).first() if student_id else linked.first()
        if not student or student.school_class_id != assignment.school_class_id:
            return Response({'detail': 'This homework is not assigned to your child.'}, status=403)
        text = (request.data.get('submission_text') or '').strip()
        upload = request.FILES.get('attachment')
        if not text and not upload:
            return Response({'detail': 'Add a written answer or attach a file.'}, status=400)
        late = timezone.localdate() > assignment.due_date
        status = 'late' if late else 'submitted'
        sub, _ = Submission.objects.update_or_create(
            assignment=assignment, student=student,
            defaults={'submission_text': text, 'attachment': upload or None,
                      'submitted_at': timezone.now(), 'status': status},
        )
        if not upload:
            sub.refresh_from_db()
        log_audit(request.user, 'homework.submitted',
                  f'Homework submitted for {student.full_name}: {assignment.title}',
                  entity='assignment', object_id=assignment.id, details={'student': student.id, 'late': late})
        return Response({'ok': True, 'status': sub.status, 'status_display': sub.get_status_display(),
                         'submitted_at': sub.submitted_at.isoformat() if sub.submitted_at else None}, status=201)


def _quiz_for_user(user, quiz_id, student_id=None):
    quiz = Quiz.objects.filter(pk=quiz_id, is_published=True).select_related('subject', 'school_class').first()
    if not quiz:
        return None, None
    linked = children_for_user(user)
    student = linked.filter(pk=student_id).first() if student_id else linked.filter(school_class=quiz.school_class).first()
    if not student or student.school_class_id != quiz.school_class_id:
        return quiz, None
    return quiz, student


class PortalQuizDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        quiz, student = _quiz_for_user(request.user, pk, request.query_params.get('student'))
        if not quiz:
            return Response({'detail': 'Quiz not found.'}, status=404)
        if not student:
            return Response({'detail': 'This quiz is not available to your child.'}, status=403)
        attempt = QuizAttempt.objects.filter(quiz=quiz, student=student).first()
        questions = [{'question': q.get('question', ''), 'options': q.get('options', []), 'marks': q.get('marks', 1)}
                     for q in (quiz.questions or [])]
        return Response({'id': quiz.id, 'title': quiz.title, 'subject': quiz.subject.name,
                         'instructions': quiz.instructions, 'duration_minutes': quiz.duration_minutes,
                         'max_score': quiz.max_score, 'questions': questions,
                         'attempted': bool(attempt), 'score': str(attempt.score) if attempt else None})


class PortalQuizSubmitView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        quiz, student = _quiz_for_user(request.user, pk, request.data.get('student'))
        if not quiz:
            return Response({'detail': 'Quiz not found.'}, status=404)
        if not student:
            return Response({'detail': 'This quiz is not available to your child.'}, status=403)
        if QuizAttempt.objects.filter(quiz=quiz, student=student).exists():
            return Response({'detail': 'This quiz has already been submitted.'}, status=400)
        answers = request.data.get('answers') or []
        if not isinstance(answers, list) or len(answers) != len(quiz.questions or []):
            return Response({'detail': 'Answer every question before submitting.'}, status=400)
        score = Decimal('0')
        for q, ans in zip(quiz.questions or [], answers):
            try:
                correct = int(q.get('answer', -1)) == int(ans)
            except Exception:
                correct = False
            if correct:
                score += Decimal(str(q.get('marks', 1) or 1))
        attempt = QuizAttempt.objects.create(quiz=quiz, student=student, answers=answers,
                                             score=score, max_score=Decimal(str(quiz.max_score)))
        log_audit(request.user, 'quiz.submitted',
                  f'{student.full_name} submitted quiz {quiz.title} ({score}/{quiz.max_score})',
                  entity='quiz', object_id=quiz.id, details={'student': student.id})
        return Response({'ok': True, 'score': str(attempt.score), 'max_score': str(attempt.max_score)}, status=201)
