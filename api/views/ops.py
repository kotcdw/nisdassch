"""Operational endpoints used by the module screens (register taking, score entry,
payments, finance summary, analytics). Thin, explicit, permission-checked."""
import hashlib
import hmac
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Avg, Count, Sum, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import CanSeeAcademics, CanSeeFees, IsSchoolAdmin, IsStaffMember
from api.scoping import accessible_class_ids, scope_classes, request_campus_id, can_use_class, require_unpublished
from accounts.audit import log_audit
from accounts.models import AuditLog
from attendance.models import Session as AttSession, Record as AttRecord
from billing.models import Invoice, InvoiceLine, Payment, MomoTransaction, FeeItem, apply_discounts_to_invoice
from billing.hubtel import request_momo
from exams.models import Exam, ExamPaper, Score
from schoolsettings.models import SchoolClass, Term
from students.models import Student


def _current_term():
    return Term.objects.filter(is_current=True).select_related('academic_year').first()


# ────────────────────────────── Attendance register ──────────────────────────────
class AttendanceRegisterView(APIView):
    """GET ?school_class=&date=  → roster with any existing marks.
       POST {school_class, date, notes?, records:[{student, status, reason?}]} → upsert session + records."""
    permission_classes = [CanSeeAcademics]

    def get(self, request):
        cls_id = request.query_params.get('school_class')
        day = request.query_params.get('date') or timezone.localdate().isoformat()
        if not cls_id:
            return Response({'detail': 'school_class is required.'}, status=400)
        ids = accessible_class_ids(request.user)
        if ids is not None and (not str(cls_id).isdigit() or int(cls_id) not in ids):
            return Response({'detail': 'You can only view registers for your assigned classes.'}, status=403)
        students = Student.objects.filter(school_class_id=cls_id, is_active=True).order_by('full_name')
        session = AttSession.objects.filter(school_class_id=cls_id, date=day).first()
        marks = {r.student_id: r for r in session.records.all()} if session else {}
        roster = [{
            'student': s.id, 'full_name': s.full_name, 'admission_no': s.admission_no, 'gender': s.gender,
            'status': marks[s.id].status if s.id in marks else None,
            'reason': marks[s.id].reason if s.id in marks else '',
        } for s in students]
        return Response({'session': session.id if session else None, 'date': day, 'school_class': int(cls_id),
                         'notes': session.notes if session else '', 'taken_by': session.taken_by.full_name if session and session.taken_by else None,
                         'roster': roster})

    def post(self, request):
        cls_id = request.data.get('school_class'); day = request.data.get('date') or timezone.localdate().isoformat()
        records = request.data.get('records') or []
        if not cls_id:
            return Response({'detail': 'school_class is required.'}, status=400)
        ids = accessible_class_ids(request.user)
        if ids is not None and (not str(cls_id).isdigit() or int(cls_id) not in ids):
            return Response({'detail': 'You can only mark registers for your assigned classes.'}, status=403)
        term = _current_term()
        session, _ = AttSession.objects.get_or_create(school_class_id=cls_id, date=day,
                                                      defaults={'term': term, 'taken_by': request.user, 'notes': request.data.get('notes', '')})
        if request.data.get('notes') is not None:
            session.notes = request.data.get('notes', ''); session.taken_by = request.user; session.save()
        valid = {'P', 'A', 'L', 'E'}
        n = 0
        for r in records:
            st = str(r.get('status') or '').upper()
            if st not in valid or not r.get('student'):
                continue
            AttRecord.objects.update_or_create(session=session, student_id=r['student'],
                                               defaults={'status': st, 'reason': (r.get('reason') or '')[:120]})
            n += 1
        if n:
            from api.notifications import notify_absence
            for rec in AttRecord.objects.filter(session=session, status='A').select_related('student'):
                try:
                    notify_absence(rec.student, session.date, 'A')
                except Exception:
                    pass
        t = session.totals
        return Response({'ok': True, 'session': session.id, 'saved': n, 'totals': t, 'present_pct': session.present_pct})


class AttendanceSummaryView(APIView):
    """GET ?days=30 → per-class attendance % and today's status."""
    permission_classes = [CanSeeAcademics]

    def get(self, request):
        days = int(request.query_params.get('days', 30))
        since = timezone.localdate() - timedelta(days=days)
        today = timezone.localdate()
        rows = []
        classes_qs = scope_classes(SchoolClass.objects.filter(is_active=True), request.user)
        cid = request_campus_id(request)
        if cid:
            classes_qs = classes_qs.filter(campus_id=cid)
        for c in classes_qs.order_by('order', 'name'):
            recs = AttRecord.objects.filter(session__school_class=c, session__date__gte=since)
            total = recs.count()
            here = recs.filter(status__in=['P', 'L']).count()
            taken_today = AttSession.objects.filter(school_class=c, date=today).exists()
            rows.append({'id': c.id, 'name': c.name, 'students': c.students.filter(is_active=True).count() if hasattr(c, 'students') else Student.objects.filter(school_class=c, is_active=True).count(),
                         'rate': round(here * 100 / total) if total else None, 'taken_today': taken_today})
        all_recs = AttRecord.objects.filter(session__date__gte=since)
        if cid:
            all_recs = all_recs.filter(session__school_class__campus_id=cid)
        tot = all_recs.count(); here = all_recs.filter(status__in=['P', 'L']).count()
        return Response({'since': since, 'overall_rate': round(here * 100 / tot) if tot else None,
                         'classes': rows, 'taken_today': sum(1 for r in rows if r['taken_today']), 'class_count': len(rows)})


# ────────────────────────────── Exam score entry ──────────────────────────────
class PaperScoresView(APIView):
    """GET → roster of the exam's class with existing scores. POST {scores:[{student, raw_score|null, absent?}]} → upsert."""
    permission_classes = [CanSeeAcademics]

    def get(self, request, pk):
        paper = ExamPaper.objects.select_related('exam__school_class', 'subject').filter(pk=pk).first()
        if not paper or not can_use_class(request.user, paper.exam.school_class_id):
            return Response({'detail': 'Paper not found.'}, status=404)
        students = Student.objects.filter(school_class=paper.exam.school_class, is_active=True).order_by('full_name')
        existing = {s.student_id: s for s in paper.scores.all()}
        rows = [{'student': s.id, 'full_name': s.full_name, 'admission_no': s.admission_no,
                 'raw_score': (existing[s.id].raw_score if s.id in existing else None),
                 'absent': existing[s.id].absent if s.id in existing else False} for s in students]
        return Response({'paper': paper.id, 'subject': paper.subject.name, 'exam': paper.exam.name, 'class_name': paper.exam.school_class.name,
                         'total_marks': paper.total_marks, 'pass_mark': paper.pass_mark, 'rows': rows})

    def post(self, request, pk):
        paper = ExamPaper.objects.select_related('exam').filter(pk=pk).first()
        if not paper or not can_use_class(request.user, paper.exam.school_class_id):
            return Response({'detail': 'Paper not found.'}, status=404)
        require_unpublished(paper.exam)
        in_class = set(Student.objects.filter(school_class_id=paper.exam.school_class_id).values_list('id', flat=True))
        n = 0; errors = []
        for r in request.data.get('scores') or []:
            sid = r.get('student')
            if not sid: continue
            try:
                sid = int(sid)
            except (TypeError, ValueError):
                errors.append({'student': sid, 'detail': 'Unknown student'}); continue
            if sid not in in_class:
                errors.append({'student': sid, 'detail': 'Not in this class'}); continue
            absent = bool(r.get('absent'))
            raw = r.get('raw_score')
            if raw in ('', None) and not absent:
                continue
            try:
                val = Decimal('0') if absent else Decimal(str(raw))
            except Exception:
                errors.append({'student': sid, 'detail': 'Invalid score'}); continue
            if val < 0 or val > paper.total_marks:
                errors.append({'student': sid, 'detail': f'Score must be between 0 and {paper.total_marks}'}); continue
            Score.objects.update_or_create(paper=paper, student_id=sid, defaults={'raw_score': val, 'absent': absent, 'graded_by': request.user})
            n += 1
        if n and paper.exam.status in ('planned', 'in_progress'):
            paper.exam.status = 'marking'; paper.exam.save(update_fields=['status'])
        if n:
            log_audit(request.user, 'scores.saved',
                      f'{n} score(s) saved for {paper.subject.name} · {paper.exam.name}',
                      entity='exam_paper', object_id=paper.id,
                      details={'saved': n, 'errors': errors[:5]})
        return Response({'ok': True, 'saved': n, 'errors': errors})


# ────────────────────────────── Billing ──────────────────────────────
class InvoicePayView(APIView):
    """POST {amount, method, reference?, notes?} → records a completed payment and recomputes the invoice."""
    permission_classes = [CanSeeFees]

    def post(self, request, pk):
        inv = Invoice.objects.filter(pk=pk).first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        try:
            amount = Decimal(str(request.data.get('amount')))
        except Exception:
            return Response({'detail': 'Enter a valid amount.'}, status=400)
        if amount <= 0:
            return Response({'detail': 'Amount must be greater than zero.'}, status=400)
        if inv.status == 'cancelled':
            return Response({'detail': 'This invoice was cancelled.'}, status=400)
        to_credit = str(request.data.get('excess_to_credit', '')).lower() in ('true', '1', 'yes')
        excess = amount - inv.balance
        if excess > Decimal('0.005') and not to_credit:
            return Response({'detail': f'Amount exceeds the outstanding balance of GHS {inv.balance:,.2f}. '
                                       'Tick "keep the extra as credit" to accept it.'}, status=400)
        method = request.data.get('method') or 'cash'
        if method not in dict(Payment._meta.get_field('method').choices) or method == 'credit':
            return Response({'detail': 'Unknown payment method.'}, status=400)
        reference = (request.data.get('reference') or '')[:80]
        on_bill = min(amount, inv.balance) if excess > 0 else amount
        p = None
        if on_bill > 0:
            p = Payment.objects.create(invoice=inv, amount=on_bill, method=method, reference=reference,
                                       status='completed', received_by=request.user, notes=request.data.get('notes') or '')
        credit = None
        if excess > Decimal('0.005'):
            from billing.models import CreditEntry
            credit = CreditEntry.objects.create(student=inv.student, kind=CreditEntry.Kind.OVERPAYMENT, amount=excess,
                                                method=method, reference=reference, invoice=inv, payment=p,
                                                created_by=request.user, note=f'Extra paid on {inv.number}')
        inv.recompute_totals()
        from api.notifications import notify_payment_receipt
        if p and str(request.data.get('notify', 'true')).lower() not in ('false', '0', 'no'):
            notify_payment_receipt(p)
        log_audit(request.user, 'payment.recorded',
                  f'Payment GHS {amount:,.2f} recorded for {inv.number} ({inv.student.full_name})',
                  entity='invoice', object_id=inv.id,
                  details={'payment': p.id if p else None, 'amount': str(amount), 'method': method, 'status': inv.status,
                           'to_credit': str(excess) if credit else '0'})
        return Response({'ok': True, 'payment': p.id if p else None, 'receipt_no': p.receipt_no if p else (credit.receipt_no if credit else ''),
                         'credit_added': credit.amount if credit else 0,
                         'invoice_status': inv.status, 'amount_paid': inv.amount_paid, 'balance': inv.balance}, status=201)


class BulkInvoiceView(APIView):
    """POST {term?, school_class?} → bulk-bill every active student (optionally one class)
    that has no invoice for the term, using the active fee items."""
    permission_classes = [CanSeeFees]

    def post(self, request):
        data = request.data or {}
        term_id = data.get('term') or data.get('term_id')
        term = Term.objects.filter(pk=term_id).first() if term_id else None
        if not term:
            term = _current_term()
        if not term:
            return Response({'detail': 'Choose a term first (or set a current term).'}, status=400)
        class_id = data.get('school_class') or data.get('school_class_id')
        students = Student.objects.filter(is_active=True)
        cid = request_campus_id(request)
        if cid:
            students = students.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))
        if class_id:
            students = students.filter(school_class_id=class_id)
        existing = set(Invoice.objects.filter(term=term).exclude(status='cancelled').values_list('student_id', flat=True))
        fee_items = list(FeeItem.objects.filter(is_active=True))
        from billing.models import StudentFeeItem
        from billing.services import bill_student
        from billing.siblings import FamilyIndex
        families = FamilyIndex()
        optional = {}
        for sid, fid in StudentFeeItem.objects.values_list('student_id', 'fee_item_id'):
            optional.setdefault(sid, set()).add(fid)
        created = []
        skipped = 0
        for s in students:
            if s.id in existing:
                skipped += 1
                continue
            inv = bill_student(s, term, fee_items, optional.get(s.id, set()), user=request.user, family_index=families)
            created.append({'number': inv.number, 'student': s.full_name, 'lines': inv.lines.count(),
                            'discount': str(inv.discount_amount), 'sibling_discount': str(inv.sibling_discount), 'credit_used': str(inv.amount_paid)})
        log_audit(request.user, 'invoice.bulk',
                  f'Bulk billing: {len(created)} invoice(s) created, {skipped} skipped',
                  entity='term', object_id=term.id,
                  details={'created': len(created), 'skipped': skipped, 'term': str(term)})
        return Response({'ok': True, 'term': term.get_name_display() if term else None, 'created': len(created), 'skipped': skipped, 'invoices': created})


class MomoCollectView(APIView):
    """POST {invoice?, phone, amount?, provider?} → request a MoMo collection via Hubtel.
    With an invoice, the amount defaults to the outstanding balance."""
    permission_classes = [CanSeeFees]

    def post(self, request):
        data = request.data or {}
        invoice_pk = data.get('invoice') or data.get('invoice_id')
        phone = (data.get('phone') or '').strip()
        if not phone:
            return Response({'detail': 'Enter the parent phone number.'}, status=400)
        inv = Invoice.objects.filter(pk=invoice_pk).first() if invoice_pk else None
        if inv is None:
            return Response({'detail': 'Choose an invoice for the MoMo request.'}, status=400)
        if inv.status == 'cancelled':
            return Response({'detail': 'Invoice is cancelled.'}, status=400)
        amount = data.get('amount')
        if amount in (None, ''):
            amount = inv.balance
        try:
            amount = Decimal(str(amount))
        except Exception:
            return Response({'detail': 'Invalid amount.'}, status=400)
        if amount <= 0:
            return Response({'detail': 'Amount must be greater than zero.'}, status=400)
        if amount > inv.balance + Decimal('0.005'):
            return Response({'detail': f'Amount exceeds the outstanding balance of GHS {inv.balance:,.2f}.'}, status=400)
        provider = data.get('provider') or 'mtn'
        res = request_momo(invoice=inv, phone=phone, amount=amount, provider=provider)
        if not res.get('ok'):
            return Response({'detail': res.get('response_message') or 'MoMo request failed.'}, status=502)
        mt = MomoTransaction.objects.create(
            invoice=inv, provider=provider, phone=phone, amount=amount,
            transaction_id=res['transaction_id'], hubtel_ref=res.get('hubtel_ref', ''),
            status='pending', response_code=res.get('response_code', ''),
            response_message=res.get('response_message', ''))
        log_audit(request.user, 'momo.requested',
                  f'MoMo collection of GHS {amount:,.2f} requested for {inv.number} ({phone})',
                  entity='invoice', object_id=inv.id, details={'transaction_id': mt.transaction_id})
        return Response({'ok': True, 'status': 'pending', 'transaction_id': mt.transaction_id,
                          'hubtel_ref': mt.hubtel_ref, 'invoice': inv.number,
                          'phone': phone, 'amount': str(amount), 'provider': provider})


class InvoiceReceiptView(APIView):
    """GET /invoices/<pk>/receipt/ → printable receipt for an invoice."""
    permission_classes = [CanSeeFees]

    def get(self, request, pk):
        inv = Invoice.objects.select_related('student', 'term__academic_year').filter(pk=pk).first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        return Response({
            'ok': True,
            'invoice': {
                'number': inv.number,
                'student': inv.student.full_name,
                'admission_no': inv.student.admission_no,
                'term': str(inv.term) if inv.term else None,
                'issue_date': inv.issue_date,
                'due_date': inv.due_date,
                'status': inv.status,
                'total': str(inv.total_amount),
                'paid': str(inv.amount_paid),
                'balance': str(inv.balance),
            },
            'lines': [{'description': l.description, 'quantity': l.quantity, 'amount': str(l.amount), 'total': str(l.line_total)} for l in inv.lines.all()],
            'payments': [{'date': p.paid_at.isoformat(), 'method': p.get_method_display(), 'amount': str(p.amount), 'reference': p.reference} for p in inv.payments.all()],
        })


class BillingSummaryView(APIView):
    permission_classes = [CanSeeFees]

    def get(self, request):
        term = _current_term()
        base = Invoice.objects.exclude(status__in=['draft', 'cancelled'])
        cid = request_campus_id(request)
        if cid:
            base = base.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
        inv = base.filter(term=term) if (term and request.query_params.get('scope') != 'all') else base
        scope = 'term'
        if term and not inv.exists():          # nothing billed this term yet → show everything
            inv, scope = base, 'all'
        agg = inv.aggregate(billed=Sum('total_amount'), discount=Sum('discount_amount'), paid=Sum('amount_paid'), n=Count('id'))
        gross_billed = agg['billed'] or Decimal('0'); discount = agg['discount'] or Decimal('0')
        billed = gross_billed - discount; paid = agg['paid'] or Decimal('0')
        overdue = inv.filter(status='overdue')
        od_agg = overdue.aggregate(total=Sum('total_amount'), discount=Sum('discount_amount'), paid=Sum('amount_paid'), n=Count('id'))
        by_status = {r['status']: r['n'] for r in inv.values('status').annotate(n=Count('id'))}
        today = timezone.localdate()
        pays = Payment.objects.filter(status='completed')
        if cid:
            pays = pays.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))
        by_method = {r['method']: r['t'] for r in pays.filter(paid_at__date__gte=today - timedelta(days=30)).values('method').annotate(t=Sum('amount'))}
        monthly = (pays.filter(paid_at__date__gte=today - timedelta(days=180)).annotate(m=TruncMonth('paid_at'))
                   .values('m').annotate(t=Sum('amount')).order_by('m'))
        return Response({
            'term': {'name': term.get_name_display(), 'year': term.academic_year.name} if term else None,
            'scope': scope,
            'billed': billed, 'discounts': discount, 'collected': paid, 'outstanding': billed - paid,
            'collection_rate': round(float(paid) * 100 / float(billed)) if billed else 0,
            'invoices': agg['n'], 'by_status': by_status,
            'overdue': {'count': od_agg['n'] or 0, 'amount': (od_agg['total'] or 0) - (od_agg['discount'] or 0) - (od_agg['paid'] or 0)},
            'collected_today': pays.filter(paid_at__date=today).aggregate(t=Sum('amount'))['t'] or 0,
            'by_method_30d': by_method,
            'monthly': [{'month': r['m'].strftime('%b %Y'), 'total': r['t']} for r in monthly],
            'defaulters': [
                {'number': i.number, 'student': i.student.full_name, 'admission_no': i.student.admission_no,
                 'outstanding': str(i.balance), 'status': i.status}
                for i in sorted(inv.select_related('student'), key=lambda x: x.balance, reverse=True)[:200]
                if i.balance > 0
            ],
        })


class FeeReminderView(APIView):
    """POST {class?, term?} → queue SMS/email fee reminders for outstanding invoices."""
    permission_classes = [CanSeeFees]

    def post(self, request):
        from api.notifications import notify_fee_reminder
        qs = Invoice.objects.filter(status__in=['issued', 'partial', 'overdue']).select_related('student', 'term')
        term_id = request.data.get('term'); class_id = request.data.get('school_class')
        cid = request_campus_id(request)
        if cid:
            qs = qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
        if term_id:
            qs = qs.filter(term_id=term_id)
        if class_id:
            qs = qs.filter(student__school_class_id=class_id)
        sent = 0
        for inv in qs:
            if inv.balance <= 0:
                continue
            try:
                notify_fee_reminder(inv.student, inv)
                sent += 1
            except Exception:
                continue
        log_audit(request.user, 'fees.reminders', f'Fee reminders queued for {sent} invoice(s)',
                  entity='invoice', object_id='', details={'count': sent})
        return Response({'ok': True, 'queued': sent})


# ────────────────────────────── Analytics ──────────────────────────────
class AnalyticsOverviewView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request):
        user = request.user
        today = timezone.localdate()
        out = {}
        # Enrolment
        cid = request_campus_id(request)
        classes = SchoolClass.objects.filter(is_active=True)
        if cid:
            classes = classes.filter(campus_id=cid)
        classes = classes.order_by('order', 'name')
        out['enrolment'] = [{'name': c.name, 'total': Student.objects.filter(school_class=c, is_active=True).count(),
                             'boys': Student.objects.filter(school_class=c, is_active=True, gender='M').count(),
                             'girls': Student.objects.filter(school_class=c, is_active=True, gender='F').count(),
                             'capacity': c.capacity} for c in classes]
        student_qs = Student.objects.filter(is_active=True)
        if cid:
            student_qs = student_qs.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))
        out['students_total'] = student_qs.count()
        out['gender'] = {g['gender']: g['n'] for g in student_qs.values('gender').annotate(n=Count('id'))}
        # Attendance trend (last 8 weeks)
        weeks = []
        for i in range(7, -1, -1):
            start = today - timedelta(days=today.weekday() + 7 * i); end = start + timedelta(days=6)
            recs = AttRecord.objects.filter(session__date__range=(start, end))
            if cid:
                recs = recs.filter(session__school_class__campus_id=cid)
            tot = recs.count(); here = recs.filter(status__in=['P', 'L']).count()
            weeks.append({'week': start.strftime('%d %b'), 'rate': round(here * 100 / tot) if tot else None})
        out['attendance_weekly'] = weeks
        # Exams: average % per class for published/marking exams in current term
        term = _current_term()
        exams_all = Exam.objects.filter(status__in=['marking', 'published'])
        if cid:
            exams_all = exams_all.filter(school_class__campus_id=cid)
        exams = exams_all.filter(term=term) if term else exams_all
        if term and not exams.exists(): exams = exams_all
        perf = []
        for e in exams.select_related('school_class'):
            scores = Score.objects.filter(paper__exam=e, absent=False).select_related('paper')
            pcts = [float(s.raw_score) * 100 / s.paper.total_marks for s in scores if s.paper.total_marks]
            if pcts:
                perf.append({'exam': e.name, 'class_name': e.school_class.name, 'average': round(sum(pcts) / len(pcts)), 'n': len(pcts)})
        out['exam_performance'] = perf
        # Fees (only if permitted)
        if user.can_see_fees():
            inv_all = Invoice.objects.exclude(status__in=['draft', 'cancelled'])
            if cid:
                inv_all = inv_all.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
            inv = inv_all.filter(term=term) if term else inv_all
            if term and not inv.exists(): inv = inv_all
            a = inv.aggregate(b=Sum('total_amount'), p=Sum('amount_paid'))
            pay_qs = Payment.objects.filter(status='completed', paid_at__date__gte=today - timedelta(days=180))
            if cid:
                pay_qs = pay_qs.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))
            monthly = (pay_qs
                       .annotate(m=TruncMonth('paid_at')).values('m').annotate(t=Sum('amount')).order_by('m'))
            out['fees'] = {'billed': a['b'] or 0, 'collected': a['p'] or 0,
                           'monthly': [{'month': r['m'].strftime('%b'), 'total': r['t']} for r in monthly]}
        return Response(out)


# ────────────────────────────── Messaging (SMS campaigns) ──────────────────────────────
from api.permissions import CanSendMessages
from messaging.models import SmsCampaign, SmsMessage
from students.models import Guardian
from accounts.models import User


def _recipients_for(campaign):
    """Resolve (phone, name) pairs for a campaign scope. De-duplicated by phone."""
    out = {}
    def add(phone, name):
        d = ''.join(ch for ch in (phone or '') if ch.isdigit())
        if len(d) >= 9: out.setdefault(d[-9:], (phone.strip(), name))
    s = campaign.scope
    if s in ('all_parents', 'one_class', 'overdue_fees'):
        gs = Guardian.objects.select_related('student').filter(student__is_active=True).exclude(phone='')
        if s == 'one_class' and campaign.scope_param:
            gs = gs.filter(student__school_class_id=campaign.scope_param) if str(campaign.scope_param).isdigit() else gs.filter(student__school_class__name__iexact=campaign.scope_param)
        if s == 'overdue_fees':
            owing = set(Invoice.objects.filter(status__in=['overdue', 'partial', 'issued']).values_list('student_id', flat=True))
            gs = gs.filter(student_id__in=owing)
        for g in gs.order_by('-is_primary'):
            add(g.phone, g.name)
    elif s == 'all_staff':
        for u in User.objects.filter(is_active=True).exclude(phone='').exclude(role='parent'):
            add(u.phone, u.full_name)
    elif s == 'custom_phones':
        for raw in (campaign.scope_param or '').replace('\n', ',').split(','):
            if raw.strip(): add(raw.strip(), '')
    return list(out.values())


class CampaignPreviewView(APIView):
    permission_classes = [CanSendMessages]
    def get(self, request, pk):
        c = SmsCampaign.objects.filter(pk=pk).first()
        if not c: return Response({'detail': 'Campaign not found.'}, status=404)
        r = _recipients_for(c)
        return Response({'count': len(r), 'sample': [{'phone': p, 'name': n} for p, n in r[:8]]})


class CampaignSendView(APIView):
    permission_classes = [CanSendMessages]
    def post(self, request, pk):
        from messaging.hubtel_sms import send_sms, is_live
        c = SmsCampaign.objects.filter(pk=pk).first()
        if not c: return Response({'detail': 'Campaign not found.'}, status=404)
        if c.status == 'sent': return Response({'detail': 'This campaign has already been sent.'}, status=400)
        body = (c.body or (c.template.body if c.template else '')).strip()
        if not body: return Response({'detail': 'The message body is empty.'}, status=400)
        recips = _recipients_for(c)
        if not recips: return Response({'detail': 'No recipients with phone numbers match this audience.'}, status=400)
        c.status = 'sending'; c.recipient_count = len(recips); c.save(update_fields=['status', 'recipient_count'])
        sent = failed = 0
        for phone, name in recips:
            text = body.replace('{name}', name or 'Parent')
            res = send_sms(phone, text)
            SmsMessage.objects.create(campaign=c, phone=phone, recipient_name=name, body=text,
                                      status='sent' if res.get('ok') else 'failed', provider_id=res.get('provider_id', ''),
                                      provider_response=str(res.get('response', ''))[:200], sent_at=timezone.now())
            if res.get('ok'): sent += 1
            else: failed += 1
        c.sent_count = sent; c.failed_count = failed; c.status = 'sent' if sent else 'failed'; c.sent_at = timezone.now()
        c.save(update_fields=['sent_count', 'failed_count', 'status', 'sent_at'])
        return Response({'ok': True, 'sent': sent, 'failed': failed, 'simulated': not is_live()})


# ────────────────────────────── Hubtel MoMo callback ──────────────────────────────
class HubtelCallbackView(APIView):
    """Receive Hubtel's MoMo status callback and reconcile the pending transaction."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        secret = getattr(settings, 'HUBTEL_CALLBACK_SECRET', '')
        if secret:
            provided = request.headers.get('X-Callback-Secret', '')
            signature = (request.headers.get('X-Hubtel-Signature') or request.headers.get('X-Signature') or '').strip()
            if signature.lower().startswith('sha256='):
                signature = signature[7:]
            valid = bool(provided and hmac.compare_digest(provided, secret))
            if not valid and signature:
                expected = hmac.new(secret.encode(), request.body, hashlib.sha256).hexdigest()
                valid = hmac.compare_digest(signature.lower(), expected.lower())
            if not valid:
                return Response({'detail': 'Invalid callback signature.'}, status=403)
        body = request.data if isinstance(request.data, dict) else {}
        data = body.get('Data') if isinstance(body.get('Data'), dict) else {}

        def pick(*keys):
            for src in (body, data):
                for key in keys:
                    value = src.get(key)
                    if value not in (None, ''):
                        return value
            return None

        code = str(pick('ResponseCode', 'responseCode', 'response_code') or '').strip()
        status_text = str(pick('Status', 'status', 'TransactionStatus') or '').strip().lower()
        message = str(pick('Message', 'message', 'ResponseMessage') or '').strip()
        client_ref = str(pick('ClientReference', 'clientReference', 'client_reference') or '').strip()
        txn_id = str(pick('TransactionId', 'transactionId', 'ExternalTransactionId', 'TransactionID') or '').strip()

        mt = None
        if client_ref:
            mt = MomoTransaction.objects.filter(transaction_id=client_ref).first()
        if mt is None and txn_id:
            mt = MomoTransaction.objects.filter(Q(transaction_id=txn_id) | Q(hubtel_ref=txn_id)).first()
        if mt is None:
            return Response({'ResponseCode': '0000', 'Message': 'Unknown transaction ignored.'})

        success_codes = {'0000', '00', '0', '200', '201'}
        success_status = {'success', 'successful', 'completed', 'complete', 'paid', 'approved'}
        failed_status = {'failed', 'failure', 'declined', 'cancelled', 'canceled', 'rejected', 'error'}
        is_success = code in success_codes or status_text in success_status
        if status_text in failed_status or (code and code not in success_codes and status_text not in success_status):
            is_success = False

        mt.raw_response = body
        mt.response_code = code[:10]
        mt.response_message = message[:200]
        if txn_id and not mt.hubtel_ref:
            mt.hubtel_ref = txn_id[:80]

        if is_success:
            if not mt.payment_id:
                payment = Payment.objects.create(
                    invoice=mt.invoice, amount=mt.amount, method='momo',
                    reference=(mt.transaction_id or txn_id)[:80], status='completed',
                    notes=f'Hubtel MoMo callback confirmed ({code or status_text or "success"}).')
                mt.payment = payment
                mt.invoice.recompute_totals()
                from api.notifications import notify_payment_receipt
                notify_payment_receipt(payment)
            mt.status = 'completed'
            log_audit(None, 'momo.callback',
                      f'MoMo payment confirmed for {mt.invoice.number} · GHS {mt.amount:,.2f}',
                      entity='momo_transaction', object_id=mt.id,
                      details={'transaction_id': mt.transaction_id, 'code': code, 'status': status_text})
        else:
            mt.status = 'failed'
            log_audit(None, 'momo.callback.failed',
                      f'MoMo payment failed for {mt.invoice.number} · GHS {mt.amount:,.2f}',
                      entity='momo_transaction', object_id=mt.id,
                      details={'transaction_id': mt.transaction_id, 'code': code, 'message': message[:120]})
        mt.save()
        return Response({'ResponseCode': '0000', 'Message': 'Callback processed.'})


class AuditLogView(APIView):
    """Recent audit-trail entries — school administrators only."""
    permission_classes = [IsSchoolAdmin]

    def get(self, request):
        qs = AuditLog.objects.select_related('actor').all()[:200]
        return Response({
            'count': AuditLog.objects.count(),
            'results': [{
                'id': a.id, 'created_at': a.created_at.isoformat(),
                'actor': a.actor.full_name if a.actor else 'System',
                'actor_email': a.actor.email if a.actor else None,
                'action': a.action, 'entity': a.entity, 'object_id': a.object_id,
                'summary': a.summary, 'details': a.details,
            } for a in qs],
        })


# ────────────────────────────── Terminal results / report cards ──────────────────────────────
from results.terminal import terminal_results, report_card_data, assessment_config
from results.models import ReportRemark as _RR


class TerminalResultsView(APIView):
    """GET ?school_class=&term= → the term's broadsheet in the Ghanaian report-card format."""
    permission_classes = [CanSeeAcademics]

    def get(self, request):
        cls_id = request.query_params.get('school_class')
        term_id = request.query_params.get('term')
        if not cls_id:
            return Response({'detail': 'school_class is required.'}, status=400)
        cls = SchoolClass.objects.filter(pk=cls_id).first()
        term = Term.objects.filter(pk=term_id).first() if term_id else _current_term()
        if not cls or not term:
            return Response({'detail': 'Choose a class and a term.'}, status=400)
        data = terminal_results(cls, term)
        data['class_name'] = cls.name
        data['term'] = {'id': term.id, 'name': term.get_name_display(), 'year': term.academic_year.name}
        # Attendance for the whole class in two queries, not two per pupil.
        from django.db.models import Count, Q as _Q
        from attendance.models import Record as _AR, Session as _AS
        sessions = _AS.objects.filter(school_class=cls,
                                      date__range=(term.start_date, term.end_date)).count()
        tally = {r['student_id']: r for r in _AR.objects
                 .filter(student__school_class=cls, session__date__range=(term.start_date, term.end_date))
                 .values('student_id')
                 .annotate(total=Count('id'), present=Count('id', filter=_Q(status__in=['P', 'L'])))}
        for row in data['students']:
            t = tally.get(row['student_id'], {})
            row['attendance_total'] = t.get('total') or sessions
            row['attendance_present'] = t.get('present', 0)
        # remarks already on file for this class + term
        remarks = _RR.objects.filter(exam__term=term, exam__school_class=cls).select_related('student')
        data['remarks'] = {r.student_id: {
            'conduct': r.conduct, 'interest': r.interest, 'attitude': r.attitude,
            'class_teacher_remark': r.class_teacher_remark, 'head_teacher_remark': r.head_teacher_remark,
            'promotion': r.promotion, 'next_term_begins': r.next_term_begins} for r in remarks}
        return Response(data)


class TerminalRemarkView(APIView):
    """POST {student, term, conduct, interest, attitude, remarks…} → save one card's remarks."""
    permission_classes = [CanSeeAcademics]

    def post(self, request):
        sid = request.data.get('student'); term_id = request.data.get('term')
        st = Student.objects.filter(pk=sid).first()
        term = Term.objects.filter(pk=term_id).first() if term_id else _current_term()
        if not st or not term:
            return Response({'detail': 'Unknown student or term.'}, status=400)
        exam = (Exam.objects.filter(school_class=st.school_class, term=term, status__in=['marking', 'published'])
                .order_by('-exam_type__is_summative', '-end_date').first())
        if not exam:
            return Response({'detail': 'No exam for this class in that term yet.'}, status=400)
        fields = {k: request.data.get(k, '') for k in
                  ('conduct', 'interest', 'attitude', 'class_teacher_remark', 'head_teacher_remark')}
        if request.data.get('promotion'):
            fields['promotion'] = request.data['promotion']
        if request.data.get('next_term_begins'):
            fields['next_term_begins'] = request.data['next_term_begins']
        rr, _ = _RR.objects.update_or_create(exam=exam, student=st, defaults={**fields, 'signed_by': request.user})
        return Response({'ok': True, 'id': rr.id})
