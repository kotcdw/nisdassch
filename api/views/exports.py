"""Exports for standard school reports, as CSV, Excel or PDF (?file=csv|xlsx|pdf)."""
import csv
import io
from decimal import Decimal

from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from api.scoping import request_campus_id, scope_students
from api.filexport import download

from attendance.models import Record as AttendanceRecord
from billing.models import FeeDiscount, Invoice, Payment
from hr.models import Payslip, StaffProfile
from schoolsettings.models import SchoolClass
from students.models import Student


def _date(value):
    return value.isoformat() if value else ''


def _writer():
    buffer = io.StringIO()
    return buffer, csv.writer(buffer)


class _Table:
    """Collects rows like csv.writer; the first row is the header."""

    def __init__(self):
        self.rows = []

    def writerow(self, row):
        self.rows.append(list(row))


TITLES = {
    'students': 'Student list', 'invoices': 'Invoices & balances', 'payments': 'Paid fees report',
    'attendance': 'Attendance register', 'staff': 'Staff register', 'payslips': 'Payroll & payslips',
    'discounts': 'Students on scholarship / discount', 'scholarships': 'Students on scholarship / discount',
    'ges_enrolment': 'GES enrolment return', 'waec_candidates': 'WAEC candidates (JHS 3)',
    'debtors': 'Debtors list',
    # Centralised reports (Phase 5 — new kinds)
    'enquiries': 'Admissions enquiries pipeline',
    'income_expense': 'Income & expenditure',
    'cashbook': 'Cashbook',
    'trial_balance': 'Trial balance',
    'balance_sheet': 'Balance sheet',
    'account_ledger': 'Account ledger',
    'journals': 'Journal entries',
    'canteen_sales': 'Canteen sales',
    'canteen_summary': 'Canteen summary',
    'leave_register': 'Leave register',
    'exam_results': 'Exam results',
    'homework': 'Homework summary',
    'audit_trail': 'Audit trail',
}


# Known export kinds (title is used for Content-Disposition and CSV header). The
# role-based access check is now delegated to permissions.allowed_report_kinds()
# so the set of permitted reports stays in one place.
from api.permissions import allowed_report_kinds, REPORT_KIND_MODULES


class ExportView(APIView):
    """GET /api/v1/exports/<kind>/ → downloadable CSV.

    Permission is per-kind: each report's required modules are declared in
    api/permissions.REPORT_KIND_MODULES. A user who signs in may only fetch
    the report kinds whose source module their role has.
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, kind):
        if kind not in REPORT_KIND_MODULES and kind not in {'discounts'}:
            return Response({'detail': 'Unknown export.'}, status=404)
        # 'discounts' is a legacy alias for 'scholarships' — keep it working
        kind_for_perm = 'scholarships' if kind == 'discounts' else kind
        if kind_for_perm not in allowed_report_kinds(request.user):
            return Response({'detail': 'Your role has not been given access to this report.'}, status=403)

        cid = request_campus_id(request)
        def students_qs():
            qs = Student.objects.select_related('school_class').prefetch_related('guardians').order_by('school_class__name', 'full_name')
            p = request.query_params
            if p.get('class'):
                qs = qs.filter(school_class_id=p['class'])
            if p.get('program'):
                qs = qs.filter(school_class__program_id=p['program'])
            if p.get('stage'):
                qs = qs.filter(stage=p['stage'])
            if p.get('gender'):
                qs = qs.filter(gender=p['gender'])
            if p.get('active') == 'true':
                qs = qs.filter(is_active=True)
            if cid:
                qs = qs.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))
            return scope_students(qs, user)

        def invoices_qs():
            qs = Invoice.objects.select_related('student', 'term__academic_year').order_by('-issue_date', '-id')
            if cid:
                qs = qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
            return qs

        writer = _Table()
        if kind == 'students':
            writer.writerow(['Admission no', 'Full name', 'Gender', 'Class', 'Stage', 'Admission date',
                             'Fee category', 'Blood group', 'Allergies', 'Phone guardian', 'Active'])
            for s in students_qs():
                guardian = s.guardians.filter(is_primary=True).first() or s.guardians.first()
                writer.writerow([
                    s.admission_no, s.full_name, s.get_gender_display(),
                    s.school_class.name if s.school_class else '', s.get_stage_display(),
                    _date(s.admission_date), s.fee_category, s.blood_group, s.allergies,
                    guardian.phone if guardian else '', 'Yes' if s.is_active else 'No',
                ])
        elif kind == 'invoices':
            writer.writerow(['Invoice', 'Student', 'Admission no', 'Term', 'Issue date', 'Due date',
                             'Status', 'Total', 'Paid', 'Balance'])
            for inv in invoices_qs():
                writer.writerow([
                    inv.number, inv.student.full_name, inv.student.admission_no, str(inv.term),
                    _date(inv.issue_date), _date(inv.due_date), inv.get_status_display(),
                    inv.total_amount, inv.amount_paid, inv.balance,
                ])
        elif kind == 'payments':
            writer.writerow(['Date', 'Receipt / invoice', 'Student', 'Class', 'Method', 'Reference', 'Received by', 'Amount'])
            pays = Payment.objects.select_related('invoice__student', 'received_by').filter(status='completed').order_by('-paid_at')
            p = request.query_params
            if p.get('date_from'):
                pays = pays.filter(paid_at__date__gte=p['date_from'])
            if p.get('date_to'):
                pays = pays.filter(paid_at__date__lte=p['date_to'])
            if cid:
                pays = pays.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))
            for p in pays:
                writer.writerow([
                    timezone.localtime(p.paid_at).strftime('%Y-%m-%d %H:%M') if p.paid_at else '', p.invoice.number,
                    p.invoice.student.full_name,
                    p.invoice.student.school_class.name if p.invoice.student.school_class_id else '',
                    p.get_method_display(), p.reference,
                    p.received_by.full_name if p.received_by else '', p.amount,
                ])
        elif kind == 'attendance':
            writer.writerow(['Date', 'Class', 'Student', 'Admission no', 'Status', 'Reason'])
            att = AttendanceRecord.objects.select_related('session__school_class', 'student').order_by('-session__date', 'student__full_name')
            if cid:
                att = att.filter(session__school_class__campus_id=cid)
            for r in att:
                writer.writerow([
                    _date(r.session.date), r.session.school_class.name, r.student.full_name,
                    r.student.admission_no, r.get_status_display(), r.reason,
                ])
        elif kind == 'staff':
            writer.writerow(['Staff no', 'Full name', 'Email', 'Role', 'Department', 'Status',
                             'Joined', 'Monthly salary', 'SSNIT number'])
            staff_qs = StaffProfile.objects.select_related('user', 'department').order_by('user__full_name')
            if cid:
                staff_qs = staff_qs.filter(Q(campus_id=cid) | Q(campus__isnull=True))
            for sp in staff_qs:
                writer.writerow([
                    sp.staff_no, sp.user.full_name, sp.user.email, sp.job_title,
                    sp.department.name if sp.department else '', sp.get_status_display(),
                    _date(sp.date_joined), sp.monthly_salary or '', sp.ssnit_number,
                ])
        elif kind == 'payslips':
            writer.writerow(['Period', 'Staff no', 'Staff name', 'Gross', 'SSNIT', 'PAYE', 'Net'])
            slips = Payslip.objects.select_related('run', 'staff__user').order_by('-run__year', '-run__month', 'staff__user__full_name')
            if cid:
                slips = slips.filter(Q(staff__campus_id=cid) | Q(staff__campus__isnull=True))
            for p in slips:
                writer.writerow([
                    f'{p.run.year}-{p.run.month:02d}', p.staff.staff_no, p.staff.user.full_name,
                    p.gross, p.ssnit, p.paye, p.net,
                ])
        elif kind in ('discounts', 'scholarships'):
            writer.writerow(['Student', 'Admission no', 'Class', 'Scholarship / discount', 'Kind', 'Value', 'Term', 'Reason', 'Active'])
            disc = FeeDiscount.objects.select_related('student__school_class', 'term').order_by('student__full_name')
            if request.query_params.get('active') == 'true':
                disc = disc.filter(is_active=True)
            if cid:
                disc = disc.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
            for d in disc:
                writer.writerow([
                    d.student.full_name, d.student.admission_no,
                    d.student.school_class.name if d.student.school_class_id else '', d.name, d.get_kind_display(),
                    f'{d.value}%' if d.kind == 'percent' else d.value,
                    str(d.term) if d.term else 'All terms', d.reason, 'Yes' if d.is_active else 'No',
                ])
        elif kind == 'ges_enrolment':
            writer.writerow(['Class', 'Boys', 'Girls', 'Total', 'Active', 'Inactive'])
            ges_classes = SchoolClass.objects.filter(is_active=True).select_related('program').order_by('order', 'name')
            if cid:
                ges_classes = ges_classes.filter(campus_id=cid)
            for c in ges_classes:
                students = c.students.all()
                boys = students.filter(gender='M').count()
                girls = students.filter(gender='F').count()
                active = students.filter(is_active=True).count()
                writer.writerow([c.name, boys, girls, boys + girls, active, max(0, boys + girls - active)])
        elif kind == 'waec_candidates':
            writer.writerow(['Admission no', 'Full name', 'Gender', 'Class', 'Date of birth', 'Guardian'])
            waec = Student.objects.filter(school_class__name__icontains='JHS 3', is_active=True).select_related('school_class').prefetch_related('guardians').order_by('full_name')
            if cid:
                waec = waec.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))
            for s in waec:
                g = s.guardians.first()
                writer.writerow([s.admission_no, s.full_name, s.get_gender_display(),
                                 s.school_class.name if s.school_class else '', _date(s.date_of_birth),
                                 g.name if g else ''])

        elif kind == 'debtors':
            rows, total = debtor_rows(request, cid)
            writer.writerow(['Student', 'Admission no', 'Class', 'Guardian phone', 'Invoices', 'Billed', 'Discount', 'Paid', 'Owing'])
            for r in rows:
                writer.writerow([r['student'], r['admission_no'], r['class_name'], r['phone'], r['invoices'],
                                 r['billed'], r['discount'], r['paid'], r['owing']])

        elif kind == 'enquiries':
            from enquiries.models import Enquiry
            writer.writerow(['Received', 'Student name', 'Guardian', 'Phone', 'Desired class', 'Source', 'Status', 'Assigned to'])
            qs = Enquiry.objects.select_related('desired_class', 'assigned_to').order_by('-created_at')
            for e in qs[:2000]:
                writer.writerow([_date(e.created_at.date() if e.created_at else None), e.student_name or '',
                                 e.parent_name or '', e.phone or '',
                                 e.desired_class.name if e.desired_class_id else '',
                                 (e.source or '').title(), (e.status or '').replace('_', ' ').title(),
                                 e.assigned_to.full_name if e.assigned_to_id else ''])

        elif kind == 'income_expense':
            from finance.models import Income, Expense
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            inc = Income.objects.select_related('type').order_by('date')
            exp = Expense.objects.filter(status='approved').select_related('type').order_by('date')
            if df: inc = inc.filter(date__gte=df); exp = exp.filter(date__gte=df)
            if dt: inc = inc.filter(date__lte=dt); exp = exp.filter(date__lte=dt)
            writer.writerow(['Date', 'Type', 'Description', 'Income', 'Expenditure'])
            total_in = total_out = Decimal('0')
            combined = sorted(list(inc) + list(exp), key=lambda x: x.date or timezone.now().date())
            for e in combined:
                is_inc = isinstance(e, Income)
                writer.writerow([_date(e.date), e.type.name if getattr(e, 'type_id', None) else '',
                                 (e.received_from if is_inc else e.paid_to) or '',
                                 e.amount if is_inc else '', '' if is_inc else e.amount])
                if is_inc: total_in += e.amount
                else: total_out += e.amount

        elif kind == 'cashbook':
            from finance.models import Income, Expense
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            writer.writerow(['Date', 'Ref', 'Narration', 'Receipt', 'Payment', 'Balance'])
            inc = Income.objects.order_by('date', 'id')
            exp = Expense.objects.filter(status='approved').order_by('date', 'id')
            if df: inc = inc.filter(date__gte=df); exp = exp.filter(date__gte=df)
            if dt: inc = inc.filter(date__lte=dt); exp = exp.filter(date__lte=dt)
            bal = Decimal('0')
            combined = sorted(list(inc) + list(exp), key=lambda x: (x.date or timezone.now().date(), x.id))
            for e in combined:
                is_inc = isinstance(e, Income)
                if is_inc: bal += e.amount
                else: bal -= e.amount
                writer.writerow([_date(e.date), f'#{e.id}', (e.received_from if is_inc else e.paid_to) or '',
                                 e.amount if is_inc else '', '' if is_inc else e.amount, bal])

        elif kind == 'trial_balance':
            from finance.models import GLAccount, JournalLine
            writer.writerow(['Code', 'Account', 'Type', 'Debit', 'Credit'])
            for a in GLAccount.objects.order_by('code', 'name'):
                debit = JournalLine.objects.filter(account=a, debit__gt=0).count()
                credit = JournalLine.objects.filter(account=a, credit__gt=0).count()
                from django.db.models import Sum
                d = JournalLine.objects.filter(account=a).aggregate(d=Sum('debit'))['d'] or Decimal('0')
                c = JournalLine.objects.filter(account=a).aggregate(c=Sum('credit'))['c'] or Decimal('0')
                if d or c:
                    writer.writerow([a.code or '', a.name, getattr(a, 'account_type', '') or '', d, c])

        elif kind == 'balance_sheet':
            from finance.models import GLAccount, JournalLine
            from django.db.models import Sum
            writer.writerow(['Section', 'Account', 'Balance'])
            for section in ('asset', 'liability', 'equity'):
                for a in GLAccount.objects.filter(account_type=section).order_by('code', 'name'):
                    d = JournalLine.objects.filter(account=a).aggregate(d=Sum('debit'))['d'] or Decimal('0')
                    c = JournalLine.objects.filter(account=a).aggregate(c=Sum('credit'))['c'] or Decimal('0')
                    bal = (d - c) if section == 'asset' else (c - d)
                    if bal:
                        writer.writerow([section.title(), a.name, bal])

        elif kind == 'account_ledger':
            from finance.models import GLAccount, JournalLine
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            writer.writerow(['Date', 'Account', 'Entry', 'Debit', 'Credit', 'Balance'])
            qs = JournalLine.objects.select_related('account', 'entry').order_by('entry__date', 'id')
            if df: qs = qs.filter(entry__date__gte=df)
            if dt: qs = qs.filter(entry__date__lte=dt)
            bal = Decimal('0')
            for l in qs[:5000]:
                bal += (l.debit or Decimal('0')) - (l.credit or Decimal('0'))
                writer.writerow([_date(l.entry.date if l.entry_id else None),
                                 l.account.name if l.account_id else '',
                                 l.entry.reference if l.entry_id else '',
                                 l.debit or '', l.credit or '', bal])

        elif kind == 'journals':
            from finance.models import JournalEntry
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            qs = JournalEntry.objects.prefetch_related('lines__account').order_by('-date', '-id')
            if df: qs = qs.filter(date__gte=df)
            if dt: qs = qs.filter(date__lte=dt)
            writer.writerow(['Date', 'Reference', 'Narration', 'Debit', 'Credit'])
            for j in qs[:2000]:
                d = sum((l.debit or Decimal('0')) for l in j.lines.all())
                c = sum((l.credit or Decimal('0')) for l in j.lines.all())
                writer.writerow([_date(j.date), j.reference or '', j.narration or '', d, c])

        elif kind == 'canteen_sales':
            from finance.models import CanteenCollection
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            qs = CanteenCollection.objects.order_by('date')
            if df: qs = qs.filter(date__gte=df)
            if dt: qs = qs.filter(date__lte=dt)
            writer.writerow(['Date', 'Cashier', 'Lunches sold', 'Amount', 'Notes'])
            for c in qs[:2000]:
                writer.writerow([_date(c.date),
                                 c.collected_by.full_name if getattr(c, 'collected_by_id', None) else '',
                                 getattr(c, 'lunches', '') or '', c.amount, (c.notes or '')[:80]])

        elif kind == 'canteen_summary':
            from finance.models import CanteenCollection, Expense
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            sales = CanteenCollection.objects.all()
            costs = Expense.objects.filter(status='approved', type__is_canteen=True) if hasattr(Expense, 'type') else Expense.objects.none()
            if df: sales = sales.filter(date__gte=df); costs = costs.filter(date__gte=df)
            if dt: sales = sales.filter(date__lte=dt); costs = costs.filter(date__lte=dt)
            from django.db.models import Sum
            s_total = sales.aggregate(s=Sum('amount'))['s'] or Decimal('0')
            c_total = costs.aggregate(c=Sum('amount'))['c'] or Decimal('0')
            writer.writerow(['Metric', 'Amount'])
            writer.writerow(['Canteen sales', s_total])
            writer.writerow(['Canteen costs', c_total])
            writer.writerow(['Net', s_total - c_total])

        elif kind == 'leave_register':
            from hr.models import LeaveRequest
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            qs = LeaveRequest.objects.select_related('staff__user').order_by('-start_date')
            if df: qs = qs.filter(start_date__gte=df)
            if dt: qs = qs.filter(end_date__lte=dt)
            writer.writerow(['Staff', 'Leave type', 'From', 'To', 'Days', 'Status', 'Reason'])
            for l in qs[:2000]:
                writer.writerow([l.staff.user.full_name if l.staff_id else '', (l.leave_type or '').title(),
                                 _date(l.start_date), _date(l.end_date),
                                 (l.end_date - l.start_date).days + 1 if (l.start_date and l.end_date) else '',
                                 (l.status or '').title(), (l.reason or '')[:120]])

        elif kind == 'exam_results':
            from exams.models import Exam, Score
            writer.writerow(['Exam', 'Class', 'Student', 'Subject', 'Raw score', 'Percent', 'Grade'])
            qs = Score.objects.select_related('paper__exam', 'paper__subject', 'student').order_by('-paper__exam__id', 'student__full_name')
            for s in qs[:3000]:
                writer.writerow([s.paper.exam.name if s.paper_id else '',
                                 s.paper.exam.school_class.name if s.paper_id and s.paper.exam.school_class_id else '',
                                 s.student.full_name if s.student_id else '',
                                 s.paper.subject.name if s.paper_id and s.paper.subject_id else '',
                                 s.raw_score if not s.absent else 'Absent',
                                 getattr(s, 'percent', '') or '',
                                 getattr(s, 'grade', '') or ''])

        elif kind == 'homework':
            from homework.models import Assignment
            p = request.query_params
            df = p.get('date_from'); dt = p.get('date_to')
            qs = Assignment.objects.select_related('school_class', 'teacher').prefetch_related('submissions').order_by('-assigned_date')
            if df: qs = qs.filter(assigned_date__gte=df)
            if dt: qs = qs.filter(assigned_date__lte=dt)
            writer.writerow(['Assigned', 'Due', 'Class', 'Subject', 'Title', 'Issued', 'Submitted', 'Graded', 'Missing'])
            for a in qs[:2000]:
                subs = list(a.submissions.all())
                writer.writerow([_date(a.assigned_date), _date(a.due_date),
                                 a.school_class.name if a.school_class_id else '',
                                 a.subject or '', a.title,
                                 len(subs),
                                 sum(1 for s in subs if s.status in ('submitted', 'graded', 'late')),
                                 sum(1 for s in subs if s.status == 'graded'),
                                 sum(1 for s in subs if s.status in ('pending', 'missing'))])

        elif kind == 'audit_trail':
            # Audit trail is produced by the audit module; leave a stub header until wired.
            writer.writerow(['Timestamp', 'Actor', 'Action', 'Object', 'Before', 'After', 'IP'])
            writer.writerow(['—', '—', 'Audit trail export will be wired to the audit log model.', '', '', '', ''])

        header, body = writer.rows[0], writer.rows[1:]
        fmt = request.query_params.get('file', 'csv')
        totals = None
        subtitle = ''
        if kind == 'debtors':
            totals = ['Total', '', '', '', sum(r[4] for r in body)] + [sum((r[i] for r in body), Decimal('0')) for i in (5, 6, 7, 8)]
            subtitle = f'{len(body)} student(s) owing'
        elif kind == 'payments':
            totals = ['Total'] + [''] * (len(header) - 2) + [sum((r[-1] for r in body), Decimal('0'))]
            p = request.query_params
            subtitle = ' to '.join(x for x in [p.get('date_from'), p.get('date_to')] if x) or 'All dates'
        elif kind == 'students':
            p = request.query_params
            if p.get('class'):
                c = SchoolClass.objects.filter(pk=p['class']).first()
                subtitle = f'Class: {c.name}' if c else ''
        return download(fmt, kind, TITLES.get(kind, kind.title()), header, body, subtitle=subtitle, totals=totals)


def debtor_rows(request, cid=None):
    """Every student with money still owing, worst first. Filters: ?class=, ?term=, ?min=."""
    from collections import OrderedDict
    p = request.query_params
    inv = (Invoice.objects.exclude(status__in=['cancelled', 'draft'])
           .select_related('student__school_class').prefetch_related('student__guardians'))
    if p.get('class'):
        inv = inv.filter(student__school_class_id=p['class'])
    if p.get('term'):
        inv = inv.filter(term_id=p['term'])
    if cid:
        inv = inv.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))
    out = OrderedDict()
    for i in inv:
        s = i.student
        r = out.setdefault(s.id, {'student_id': s.id, 'student': s.full_name, 'admission_no': s.admission_no,
                                  'class_name': s.school_class.name if s.school_class_id else '',
                                  'phone': '', 'invoices': 0, 'billed': Decimal('0'), 'discount': Decimal('0'),
                                  'paid': Decimal('0'), 'owing': Decimal('0'), 'overdue': False,
                                  'not_due': Decimal('0'), 'd0_30': Decimal('0'), 'd31_60': Decimal('0'),
                                  'd61_90': Decimal('0'), 'd90_plus': Decimal('0')})
        if not r['phone']:
            g = next((g for g in s.guardians.all() if g.is_primary), None) or next(iter(s.guardians.all()), None)
            r['phone'] = g.phone if g else ''
        r['invoices'] += 1
        r['billed'] += i.total_amount
        r['discount'] += i.discount_amount
        r['paid'] += i.amount_paid
        r['owing'] += i.balance
        if i.status == 'overdue' or (i.due_date and i.due_date < timezone.localdate() and i.balance > 0):
            r['overdue'] = True
        if i.balance > 0:
            # ageing: days since the bill fell due (issue date when there is no due date)
            age = (timezone.localdate() - (i.due_date or i.issue_date)).days
            bucket = ('not_due' if age < 0 else 'd0_30' if age <= 30 else 'd31_60' if age <= 60
                      else 'd61_90' if age <= 90 else 'd90_plus')
            r[bucket] += i.balance
    minimum = Decimal(p.get('min') or '0.01')
    rows = sorted((r for r in out.values() if r['owing'] >= minimum), key=lambda r: -r['owing'])
    return rows, sum((r['owing'] for r in rows), Decimal('0'))


class ReportBuilderView(APIView):
    """GET /api/v1/exports/builder/?dataset=students&columns=full_name,class_name
    Returns a CSV with only the selected columns for the chosen dataset."""
    permission_classes = [permissions.IsAuthenticated]

    def _datasets(self, cid=None):
        def campus_students(qs):
            if not cid:
                return qs
            return qs.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))

        def campus_invoices(qs):
            if not cid:
                return qs
            return qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))

        def campus_payments(qs):
            if not cid:
                return qs
            return qs.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))

        return {
            'students': ('students', [
                ('admission_no', 'Admission no', 'Admission no'),
                ('full_name', 'Full name', 'Full name'),
                ('gender', 'Gender', 'Gender'),
                ('class_name', 'Class', 'Class'),
                ('stage', 'Stage', 'Stage'),
            ], campus_students(Student.objects.select_related('school_class').order_by('full_name')), {
                'admission_no': lambda s: s.admission_no, 'full_name': lambda s: s.full_name,
                'gender': lambda s: s.get_gender_display(), 'class_name': lambda s: s.school_class.name if s.school_class else '',
                'stage': lambda s: s.get_stage_display(),
            }),
            'invoices': ('invoices', [
                ('number', 'Invoice', 'Invoice'), ('student', 'Student', 'Student'),
                ('term', 'Term', 'Term'), ('status', 'Status', 'Status'),
                ('total', 'Total', 'Total'), ('discount', 'Discount', 'Discount'),
                ('paid', 'Paid', 'Paid'), ('balance', 'Balance', 'Balance'),
            ], campus_invoices(Invoice.objects.select_related('student', 'term').order_by('-issue_date')), {
                'number': lambda i: i.number, 'student': lambda i: i.student.full_name,
                'term': lambda i: str(i.term), 'status': lambda i: i.get_status_display(),
                'total': lambda i: i.total_amount, 'discount': lambda i: i.discount_amount,
                'paid': lambda i: i.amount_paid, 'balance': lambda i: i.balance,
            }),
            'payments': ('payments', [
                ('date', 'Date', 'Date'), ('invoice', 'Invoice', 'Invoice'),
                ('student', 'Student', 'Student'), ('amount', 'Amount', 'Amount'),
                ('method', 'Method', 'Method'), ('status', 'Status', 'Status'),
            ], campus_payments(Payment.objects.select_related('invoice__student').order_by('-paid_at')), {
                'date': lambda p: p.paid_at.isoformat() if p.paid_at else '',
                'invoice': lambda p: p.invoice.number, 'student': lambda p: p.invoice.student.full_name,
                'amount': lambda p: p.amount, 'method': lambda p: p.get_method_display(),
                'status': lambda p: p.get_status_display(),
            }),
            'attendance': ('attendance', [
                ('date', 'Date', 'Date'), ('class', 'Class', 'Class'),
                ('student', 'Student', 'Student'), ('status', 'Status', 'Status'),
            ], (AttendanceRecord.objects.select_related('session__school_class', 'student').filter(session__school_class__campus_id=cid) if cid else AttendanceRecord.objects.select_related('session__school_class', 'student')).order_by('-session__date'), {
                'date': lambda r: _date(r.session.date), 'class': lambda r: r.session.school_class.name,
                'student': lambda r: r.student.full_name, 'status': lambda r: r.get_status_display(),
            }),
            'staff': ('staff', [
                ('staff_no', 'Staff no', 'Staff no'), ('full_name', 'Full name', 'Full name'),
                ('email', 'Email', 'Email'), ('department', 'Department', 'Department'),
                ('status', 'Status', 'Status'), ('salary', 'Monthly salary', 'Monthly salary'),
            ], ((StaffProfile.objects.select_related('user', 'department').filter(Q(campus_id=cid) | Q(campus__isnull=True))) if cid else StaffProfile.objects.select_related('user', 'department')).order_by('user__full_name'), {
                'staff_no': lambda s: s.staff_no, 'full_name': lambda s: s.user.full_name,
                'email': lambda s: s.user.email, 'department': lambda s: s.department.name if s.department else '',
                'status': lambda s: s.get_status_display(), 'salary': lambda s: s.monthly_salary or '',
            }),
            'payslips': ('payslips', [
                ('period', 'Period', 'Period'), ('staff', 'Staff', 'Staff'),
                ('gross', 'Gross', 'Gross'), ('ssnit', 'SSNIT', 'SSNIT'),
                ('paye', 'PAYE', 'PAYE'), ('net', 'Net', 'Net'),
            ], ((Payslip.objects.select_related('run', 'staff__user').filter(Q(staff__campus_id=cid) | Q(staff__campus__isnull=True))) if cid else Payslip.objects.select_related('run', 'staff__user')), {
                'period': lambda p: f'{p.run.year}-{p.run.month:02d}', 'staff': lambda p: p.staff.user.full_name,
                'gross': lambda p: p.gross, 'ssnit': lambda p: p.ssnit, 'paye': lambda p: p.paye, 'net': lambda p: p.net,
            }),
        }

    def get(self, request):
        user = request.user
        dataset = request.query_params.get('dataset', 'students')
        data = self._datasets(request_campus_id(request)).get(dataset)
        if not data:
            return Response({'detail': 'Unknown dataset.'}, status=404)
        kind, fields, queryset, getters = data
        allowed = {
            'students': user.is_school_admin or user.has_role('bursar', 'teacher'),
            'invoices': user.can_see_fees(), 'payments': user.can_see_fees(),
            'attendance': user.can_see_academics(), 'staff': user.can_manage_staff(),
            'payslips': user.can_manage_staff(),
        }
        if not allowed.get(kind):
            return Response({'detail': 'You do not have permission to export this dataset.'}, status=403)
        requested = [c.strip() for c in (request.query_params.get('columns') or '').split(',') if c.strip()]
        selected = [(k, label) for k, label, *_rest in fields if not requested or k in requested]
        if not selected:
            selected = [(k, label) for k, label, *_rest in fields]
        buffer, writer = _writer()
        writer.writerow([label for _, label in selected])
        for obj in queryset:
            writer.writerow([getters[k](obj) for k, _ in selected])
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="nisdas-builder-{dataset}-{timezone.localdate().isoformat()}.csv"'
        response.write('\ufeff')
        response.write(buffer.getvalue())
        return response
