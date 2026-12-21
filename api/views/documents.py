"""PDF downloads and bulk email endpoints for invoices, receipts and report cards."""
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.notifications import queue_email
from api.pdf import bulk_report_cards_pdf, invoice_pdf, report_card_pdf
from api.docx_story import document_response
from api.permissions import CanSeeAcademics, CanSeeFees
from api.scoping import accessible_class_ids
from api.views.portal import children_for_user
from billing.models import Invoice
from exams.models import Exam
from students.models import Student


def _pdf_response(content, filename):
    response = HttpResponse(content, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _guardian_emails(student):
    emails = []
    for g in student.guardians.all():
        if g.email and g.email.lower() not in [e.lower() for e in emails]:
            emails.append(g.email)
    return emails


def _can_view_student(user, student):
    if not user or not user.is_authenticated:
        return False
    if user.is_school_admin or user.can_see_academics():
        ids = accessible_class_ids(user)
        if ids is None or student.school_class_id in ids:
            return True
    return children_for_user(user).filter(id=student.id).exists()


class InvoicePDFView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        inv = Invoice.objects.select_related('student__school_class', 'term__academic_year').prefetch_related('lines', 'payments').filter(pk=pk).first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        allowed = request.user.can_see_fees() or children_for_user(request.user).filter(id=inv.student_id).exists()
        if not allowed:
            return Response({'detail': 'You do not have permission to download this invoice.'}, status=403)
        kind = 'receipt' if request.query_params.get('kind') == 'receipt' else 'invoice'
        return document_response(request, lambda: invoice_pdf(inv, kind=kind), f'{kind}-{inv.number}')


class InvoicePdfEmailView(APIView):
    permission_classes = [CanSeeFees]

    def post(self, request, pk):
        inv = Invoice.objects.select_related('student__school_class', 'term').prefetch_related('lines', 'payments').filter(pk=pk).first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        emails = _guardian_emails(inv.student)
        if not emails:
            return Response({'detail': 'No guardian email address on record for this student.'}, status=400)
        content = invoice_pdf(inv, kind='receipt')
        subject = f'Receipt {inv.number} — Naylor International S.D.A School'
        body = (f'Dear parent,\n\nPlease find attached receipt {inv.number} for {inv.student.full_name}.\n'
                f'Balance due: GHS {inv.balance:,.2f}.\n\nThank you,\nNaylor International S.D.A School')
        for email in emails:
            queue_email(email, subject, body, kind='receipt', attachments=[(f'receipt-{inv.number}.pdf', content, 'application/pdf')])
        log_audit(request.user, 'invoice.receipt.emailed', f'Receipt {inv.number} queued for {len(emails)} guardian(s)',
                  entity='invoice', object_id=inv.id, details={'emails': emails})
        return Response({'ok': True, 'queued': len(emails)})


class StudentReportCardPDFView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, student_id):
        exam_id = request.query_params.get('exam')
        if not exam_id:
            return Response({'detail': 'exam query parameter is required.'}, status=400)
        student = Student.objects.filter(pk=student_id).first()
        exam = Exam.objects.filter(pk=exam_id).first()
        if not student or not exam:
            return Response({'detail': 'Student or exam not found.'}, status=404)
        if not _can_view_student(request.user, student):
            return Response({'detail': 'You do not have permission to download this report card.'}, status=403)
        try:
            return document_response(request, lambda: report_card_pdf(student.id, exam.id),
                                     f'report-card-{student.admission_no.replace("/", "-")}-{exam.id}')
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=400)


class ExamReportCardsPDFView(APIView):
    permission_classes = [CanSeeAcademics]

    def get(self, request, pk):
        exam = Exam.objects.filter(pk=pk).first()
        if not exam:
            return Response({'detail': 'Exam not found.'}, status=404)
        ids = accessible_class_ids(request.user)
        if ids is not None and exam.school_class_id not in ids:
            return Response({'detail': 'You can only print report cards for your assigned classes.'}, status=403)
        return document_response(request, lambda: bulk_report_cards_pdf(exam.id)[0], f'report-cards-{exam.id}')


class ExamReportCardsEmailView(APIView):
    permission_classes = [CanSeeAcademics]

    def post(self, request, pk):
        exam = Exam.objects.select_related('school_class', 'term').filter(pk=pk).first()
        if not exam:
            return Response({'detail': 'Exam not found.'}, status=404)
        ids = accessible_class_ids(request.user)
        if ids is not None and exam.school_class_id not in ids:
            return Response({'detail': 'You can only email report cards for your assigned classes.'}, status=403)
        content, rows = bulk_report_cards_pdf(exam.id)
        queued = 0
        skipped = 0
        for row in rows:
            student = row['student']
            emails = _guardian_emails(student)
            if not emails:
                skipped += 1
                continue
            subject = f'Report card — {exam.name}'
            body = (f'Dear parent,\n\nPlease find attached the terminal report for {student.full_name} ({exam.school_class.name}).\n'
                    f'Class average: {round(sum(r["average"] for r in rows if r["average"] is not None) / max(1, len([r for r in rows if r["average"] is not None])))}%.\n\nThank you,\nNaylor International S.D.A School')
            filename = f'report-card-{student.admission_no.replace("/", "-")}.pdf'
            for email in emails:
                queue_email(email, subject, body, kind='report_card', attachments=[(filename, content, 'application/pdf')])
                queued += 1
        log_audit(request.user, 'report_cards.emailed', f'Report cards for {exam.name} queued to {queued} email(s)',
                  entity='exam', object_id=exam.id, details={'queued': queued, 'skipped': skipped})
        return Response({'ok': True, 'queued': queued, 'skipped_no_email': skipped, 'students': len(rows)})


# ────────────────────────────── Terminal report cards (PDF / Word) ──────────────────────────────
from api.report_card import terminal_report_card_pdf
from api.report_card_docx import terminal_report_card_docx, DOCX_AVAILABLE
from results.terminal import terminal_results as _terminal
from schoolsettings.models import SchoolClass as _SC, Term as _Term
from students.models import Student as _Student


def _doc_response(content, filename, fmt):
    ct = ('application/vnd.openxmlformats-officedocument.wordprocessingml.document'
          if fmt == 'docx' else 'application/pdf')
    r = HttpResponse(content, content_type=ct)
    r['Content-Disposition'] = f'attachment; filename="{filename}.{fmt}"'
    return r


def _resolve_fmt(request):
    fmt = (request.query_params.get('format') or request.query_params.get('fmt') or 'pdf').lower()
    if fmt in ('word', 'doc'):
        fmt = 'docx'
    return fmt if fmt in ('pdf', 'docx') else 'pdf'


class TerminalReportCardView(APIView):
    """Report cards in the Ghanaian terminal format.

    GET ?term=&student=        → one card
    GET ?term=&school_class=   → every card in the class, one per page
    &format=pdf|docx
    """
    permission_classes = [CanSeeAcademics]

    def get(self, request):
        fmt = _resolve_fmt(request)
        if fmt == 'docx' and not DOCX_AVAILABLE:
            return Response({'detail': 'Word export is not available on this server yet — '
                                       'install python-docx, then try again.'}, status=503)
        term = _Term.objects.filter(pk=request.query_params.get('term')).first()
        if not term:
            term = _Term.objects.filter(is_current=True).first()
        if not term:
            return Response({'detail': 'No term selected.'}, status=400)

        sid = request.query_params.get('student')
        cls_id = request.query_params.get('school_class')
        if sid:
            st = _Student.objects.filter(pk=sid).first()
            if not st:
                return Response({'detail': 'Student not found.'}, status=404)
            ids, name = [st.id], f'report-card-{st.admission_no or st.id}'.replace('/', '-')
        elif cls_id:
            cls = _SC.objects.filter(pk=cls_id).first()
            if not cls:
                return Response({'detail': 'Class not found.'}, status=404)
            data = _terminal(cls, term)
            ids = [s['student_id'] for s in data['students']]
            if not ids:
                return Response({'detail': 'No students with results in this class for that term.'}, status=400)
            name = f'report-cards-{cls.name}-{term.get_name_display()}'.replace(' ', '-').replace('/', '-')
        else:
            return Response({'detail': 'Pass a student or a school_class.'}, status=400)

        content = (terminal_report_card_docx(ids, term) if fmt == 'docx'
                   else terminal_report_card_pdf(ids, term))
        return _doc_response(content, name, fmt)
