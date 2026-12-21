"""Dashboard endpoints — summary + rich analytics for the main screen."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
from django.db.models import Sum, Count, Q
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response

from students.models import Student
from attendance.models import Record
from billing.models import Invoice, InvoiceLine, FeeItem, Payment
from enquiries.models import Enquiry, VisitorLog
from hr.models import StaffProfile, LeaveRequest, PayrollRun
from schoolsettings.models import Term, SchoolProfile, AcademicYear, SchoolClass, Program, GradeType
from timetable.models import Subject, Period
from accounts.models import User
from news.models import Announcement
from api.permissions import IsStaffMember
from api.scoping import request_campus_id


def _campus_students(qs, cid):
    if not cid:
        return qs
    return qs.filter(Q(campus_id=cid) | Q(campus__isnull=True, school_class__campus_id=cid))


def _campus_invoices(qs, cid):
    if not cid:
        return qs
    return qs.filter(Q(student__campus_id=cid) | Q(student__campus__isnull=True, student__school_class__campus_id=cid))


def _campus_payments(qs, cid):
    if not cid:
        return qs
    return qs.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))


def _campus_attendance(qs, cid):
    return qs.filter(session__school_class__campus_id=cid) if cid else qs


def _campus_staff(qs, cid):
    return qs.filter(Q(campus_id=cid) | Q(campus__isnull=True)) if cid else qs


def _campus_classes(qs, cid):
    return qs.filter(campus_id=cid) if cid else qs


class DashboardSummaryView(APIView):
    permission_classes = [IsStaffMember]

    def get(self, request):
        user = request.user
        can_fees = bool(user.can_see_fees())
        can_hr = bool(user.can_manage_staff())
        can_admin = bool(user.is_school_admin)

        today = timezone.localdate()
        month_start = date(today.year, today.month, 1)
        thirty_days_ago = today - timedelta(days=30)
        prior_30_start = thirty_days_ago - timedelta(days=30)
        cid = request_campus_id(request)

        student_qs = _campus_students(Student.objects.all(), cid)

        # Students
        students_total = student_qs.filter(is_active=True).count()
        students_new_this_month = student_qs.filter(
            is_active=True, admission_date__gte=month_start
        ).count()

        # Billing (only for roles that can see fees)
        if can_fees:
            income_month = _campus_payments(Payment.objects.filter(
                status='completed', paid_at__date__gte=month_start), cid
            ).aggregate(s=Sum('amount'))['s'] or Decimal('0')

            billed_month = _campus_invoices(Invoice.objects.filter(
                issue_date__gte=month_start), cid
            ).aggregate(s=Sum('total_amount'))['s'] or Decimal('0')

            overdue_qs = _campus_invoices(Invoice.objects.filter(
                status__in=['issued', 'partial'], due_date__lt=today), cid)
            overdue_count = overdue_qs.count()
            overdue_amount = overdue_qs.aggregate(s=Sum('total_amount'))['s'] or Decimal('0')
        else:
            income_month = Decimal('0')
            billed_month = Decimal('0')
            overdue_count = 0
            overdue_amount = Decimal('0')

        collection_pct = int((income_month / billed_month * 100)) if billed_month else 0

        # Attendance (30d)
        att_30 = _campus_attendance(Record.objects.filter(session__date__gte=thirty_days_ago), cid)
        att_30_present = att_30.filter(status__in=['P', 'L']).count()
        att_30_total = att_30.count()
        att_pct = round((att_30_present / att_30_total * 100), 1) if att_30_total else 0

        # Enquiries (admissions staff only)
        new_enq = Enquiry.objects.filter(status='new').count() if can_admin else 0
        contacted_enq = Enquiry.objects.filter(status='contacted').count() if can_admin else 0

        # HR (staff managers only)
        if can_hr:
            staff_qs = _campus_staff(StaffProfile.objects.all(), cid)
            active_staff = staff_qs.filter(status='active').count()
            on_leave = staff_qs.filter(status='leave').count()
        else:
            active_staff = 0
            on_leave = 0

        # Current term + school
        current_term = Term.objects.filter(is_current=True).first()
        school = SchoolProfile.objects.first()

        # Income by category (month)
        from billing.models import InvoiceLine, FeeItem
        if can_fees:
            lines = InvoiceLine.objects.filter(invoice__issue_date__gte=month_start)
            if cid:
                lines = lines.filter(Q(invoice__student__campus_id=cid) | Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=cid))
            by_category = (
                lines.values('fee_item__category')
                .annotate(total=Sum('amount'))
                .order_by('-total')
            )
        else:
            by_category = []

        return Response({
            'school': {
                'name': school.name if school else 'NISDAS',
                'motto': school.motto if school else '',
                'currency_symbol': school.currency_symbol if school else '₵',
            },
            'current_term': {
                'name': current_term.get_name_display() if current_term else None,
                'year': current_term.academic_year.name if current_term else None,
            } if current_term else None,
            'kpis': {
                'students_total': students_total,
                'students_new_this_month': students_new_this_month,
                'income_month': float(income_month),
                'collection_pct': collection_pct,
                'att_pct': att_pct,
                'enquiries_new': new_enq,
                'enquiries_contacted': contacted_enq,
                'active_staff': active_staff,
                'on_leave': on_leave,
                'overdue_count': overdue_count,
                'overdue_amount': float(overdue_amount),
            },
            'setup': {
                'years': AcademicYear.objects.count(),
                'terms': Term.objects.count(),
                'programmes': Program.objects.count(),
                'classes': _campus_classes(SchoolClass.objects.all(), cid).count(),
                'subjects': Subject.objects.count(),
                'grade_bands': GradeType.objects.count(),
            },
            'income_by_category': [
                {'category': row['fee_item__category'] or 'other', 'total': float(row['total'] or 0)}
                for row in by_category
            ],
        })


# ---------------------------------------------------------------------------
# Rich analytics dashboard
# ---------------------------------------------------------------------------

def _num(value):
    return float(value or 0)


def _dec(value):
    return value if isinstance(value, Decimal) else Decimal(str(value or 0))


def _rate(part, whole, digits=1):
    if not whole:
        return 0
    return round(float(part) * 100.0 / float(whole), digits)


def _month_starts(count):
    today = timezone.localdate()
    starts = []
    for i in range(count - 1, -1, -1):
        month = today.month - i
        year = today.year
        while month <= 0:
            month += 12
            year -= 1
        starts.append(date(year, month, 1))
    return starts


def _payment_period(qs):
    agg = qs.aggregate(total=Sum('amount'), n=Count('id'))
    return {'amount': _num(agg['total']), 'count': agg['n'] or 0}


def _daily_payments(payments, days=14):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    rows = (payments.filter(paid_at__date__gte=start, paid_at__date__lte=today)
            .annotate(d=TruncDate('paid_at')).values('d')
            .annotate(total=Sum('amount'), n=Count('id')))
    by_day = {r['d']: r for r in rows if r['d']}
    out = []
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        row = by_day.get(day)
        out.append({
            'date': day.isoformat(),
            'label': day.strftime('%d %b'),
            'short': day.strftime('%a') if days <= 7 else day.strftime('%d'),
            'amount': _num(row['total']) if row else 0,
            'count': row['n'] if row else 0,
        })
    return out


def _weekly_payments(payments, weeks=8):
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    start = week_start - timedelta(weeks=weeks - 1)
    rows = payments.filter(paid_at__date__gte=start, paid_at__date__lte=today).values_list('paid_at__date', 'amount')
    buckets = defaultdict(lambda: {'amount': Decimal('0'), 'count': 0})
    for day, amount in rows:
        if not day:
            continue
        ws = day - timedelta(days=day.weekday())
        buckets[ws]['amount'] += _dec(amount)
        buckets[ws]['count'] += 1
    out = []
    for i in range(weeks - 1, -1, -1):
        ws = week_start - timedelta(weeks=i)
        bucket = buckets.get(ws, {'amount': Decimal('0'), 'count': 0})
        out.append({
            'start': ws.isoformat(),
            'end': (ws + timedelta(days=6)).isoformat(),
            'label': ws.strftime('%d %b'),
            'amount': _num(bucket['amount']),
            'count': bucket['count'],
        })
    return out


def _monthly_payments(payments, months=6):
    starts = _month_starts(months)
    rows = (payments.filter(paid_at__date__gte=starts[0])
            .annotate(m=TruncMonth('paid_at')).values('m')
            .annotate(total=Sum('amount'), n=Count('id')))
    by_month = {(r['m'].year, r['m'].month): r for r in rows if r['m']}
    out = []
    for d in starts:
        row = by_month.get((d.year, d.month))
        out.append({
            'key': d.strftime('%Y-%m'),
            'label': d.strftime('%b %Y'),
            'short': d.strftime('%b'),
            'amount': _num(row['total']) if row else 0,
            'count': row['n'] if row else 0,
        })
    return out


def _method_rows(qs):
    labels = dict(Payment._meta.get_field('method').choices)
    rows = qs.values('method').annotate(total=Sum('amount'), n=Count('id'))
    out = [{
        'key': r['method'],
        'label': labels.get(r['method'], (r['method'] or 'other').title()),
        'amount': _num(r['total']),
        'count': r['n'],
    } for r in rows]
    return sorted(out, key=lambda x: -x['amount'])


def _category_income(payments):
    """Income by fee category — each payment is allocated across its invoice lines."""
    labels = dict(FeeItem._meta.get_field('category').choices)
    totals = defaultdict(lambda: Decimal('0'))
    qs = payments.select_related('invoice').prefetch_related('invoice__lines__fee_item')
    for payment in qs:
        invoice = payment.invoice
        total = _dec(invoice.total_amount)
        lines = list(invoice.lines.all())
        if total <= 0 or not lines:
            totals['other'] += _dec(payment.amount)
            continue
        for line in lines:
            key = line.fee_item.category if line.fee_item_id and line.fee_item else 'other'
            share = (_dec(line.amount) * line.quantity) / total
            totals[key] += _dec(payment.amount) * share
    out = [{
        'key': key,
        'label': labels.get(key, key.replace('_', ' ').title()),
        'amount': round(_num(value), 2),
    } for key, value in totals.items() if value > 0]
    return sorted(out, key=lambda x: -x['amount'])


class DashboardAnalyticsView(APIView):
    """All statistics needed by the analytic dashboard, scoped to the user's role."""
    permission_classes = [IsStaffMember]

    def get(self, request):
        user = request.user
        can_fees = bool(user.can_see_fees())
        can_hr = bool(user.can_manage_staff())
        can_admin = bool(user.is_school_admin)
        can_academics = bool(user.can_see_academics())

        today = timezone.localdate()
        now = timezone.now()
        month_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())
        term = Term.objects.filter(is_current=True).select_related('academic_year').first()
        school = SchoolProfile.objects.first()

        current_term = None
        if term:
            current_term = {
                'id': term.id,
                'name': term.get_name_display(),
                'year': term.academic_year.name,
                'start_date': term.start_date.isoformat(),
                'end_date': term.end_date.isoformat(),
            }

        # ---------- students ----------
        cid = request_campus_id(request)
        all_students = _campus_students(Student.objects.all(), cid)
        classes_qs = _campus_classes(SchoolClass.objects.all(), cid)
        students = all_students.filter(is_active=True)
        total_active = students.count()
        total_all = all_students.count()
        new_this_month = students.filter(admission_date__gte=month_start).count()
        new_this_term = students.filter(admission_date__range=(term.start_date, term.end_date)).count() if term else 0
        unassigned = students.filter(school_class__isnull=True).count()

        gender_labels = dict(Student._meta.get_field('gender').choices)
        gender_counts = Counter(students.values_list('gender', flat=True))
        by_gender = [{'key': key, 'label': gender_labels.get(key, key or 'Other'), 'count': count}
                     for key, count in sorted(gender_counts.items(), key=lambda kv: (-kv[1], kv[0] or ''))]
        if not by_gender:
            by_gender = [{'key': 'M', 'label': 'Male', 'count': 0}, {'key': 'F', 'label': 'Female', 'count': 0}]

        stage_labels = dict(Student._meta.get_field('stage').choices)
        stage_counts = Counter(students.values_list('stage', flat=True))
        by_stage = [{'key': key, 'label': label, 'count': stage_counts.get(key, 0)}
                    for key, label in Student._meta.get_field('stage').choices]

        class_rows = []
        for c in (classes_qs.select_related('program').annotate(
                total=Count('students', filter=Q(students__is_active=True)),
                boys=Count('students', filter=Q(students__is_active=True, students__gender='M')),
                girls=Count('students', filter=Q(students__is_active=True, students__gender='F')),
            ).order_by('program__level', 'order', 'name')):
            class_rows.append({
                'id': c.id, 'name': c.name, 'programme': c.program.name, 'programme_id': c.program_id,
                'is_active': c.is_active, 'capacity': c.capacity, 'total': c.total,
                'boys': c.boys, 'girls': c.girls,
                'utilization_pct': _rate(c.total, c.capacity, 0),
            })

        programme_map = {}
        for row in class_rows:
            p = programme_map.setdefault(row['programme_id'], {
                'id': row['programme_id'], 'name': row['programme'], 'classes': 0, 'active_classes': 0,
                'students': 0, 'capacity': 0,
            })
            p['classes'] += 1
            if row['is_active']:
                p['active_classes'] += 1
            p['students'] += row['total']
            p['capacity'] += row['capacity']
        programme_rows = list(programme_map.values())
        for p in programme_rows:
            p['utilization_pct'] = _rate(p['students'], p['capacity'], 0)

        fee_category_counts = Counter(students.values_list('fee_category', flat=True))
        standard_count = fee_category_counts.get('Standard', 0)
        fee_categories = [{'label': key or 'Standard', 'count': count}
                          for key, count in fee_category_counts.most_common()]

        admission_rows = (students.filter(admission_date__gte=_month_starts(6)[0])
                          .annotate(m=TruncMonth('admission_date')).values('m')
                          .annotate(n=Count('id')))
        admissions_by_month = {(r['m'].year, r['m'].month): r['n'] for r in admission_rows if r['m']}
        admission_trend = [{
            'key': d.strftime('%Y-%m'), 'label': d.strftime('%b %Y'), 'short': d.strftime('%b'),
            'count': admissions_by_month.get((d.year, d.month), 0),
        } for d in _month_starts(6)]

        att_30 = _campus_attendance(Record.objects.filter(session__date__gte=today - timedelta(days=30)), cid)
        att_30_total = att_30.count()
        att_30_present = att_30.filter(status__in=['P', 'L']).count()
        att_today = _campus_attendance(Record.objects.filter(session__date=today), cid)
        att_today_total = att_today.count()
        att_today_present = att_today.filter(status__in=['P', 'L']).count()
        attendance_30d = {
            'total_marked': att_30_total, 'present': att_30_present,
            'present_pct': round(_rate(att_30_present, att_30_total, 1), 1) if att_30_total else 0,
        }
        attendance_today = {
            'total_marked': att_today_total, 'present': att_today_present,
            'present_pct': round(_rate(att_today_present, att_today_total, 1), 1) if att_today_total else 0,
        }

        # ---------- school settings ----------
        prof = school
        profile_fields = [
            {'key': 'name', 'label': 'School name', 'done': bool(prof and prof.name.strip())},
            {'key': 'short_name', 'label': 'Short name', 'done': bool(prof and prof.short_name.strip())},
            {'key': 'motto', 'label': 'Motto', 'done': bool(prof and prof.motto.strip())},
            {'key': 'logo', 'label': 'School logo', 'done': bool(prof and prof.logo)},
            {'key': 'address', 'label': 'Address', 'done': bool(prof and prof.address.strip())},
            {'key': 'phone', 'label': 'Phone', 'done': bool(prof and prof.phone.strip())},
            {'key': 'email', 'label': 'Email', 'done': bool(prof and prof.email.strip())},
            {'key': 'website', 'label': 'Website', 'done': bool(prof and prof.website.strip())},
            {'key': 'headmaster_name', 'label': 'Headmaster name', 'done': bool(prof and prof.headmaster_name.strip())},
            {'key': 'established', 'label': 'Established year', 'done': bool(prof and prof.established)},
        ]
        profile_complete = round(sum(1 for f in profile_fields if f['done']) * 100 / len(profile_fields))
        capacity_total = sum(c['capacity'] for c in class_rows if c['is_active'])
        term_progress = None
        if term:
            days_total = max((term.end_date - term.start_date).days + 1, 1)
            days_elapsed = min(max((today - term.start_date).days + 1, 0), days_total)
            term_progress = {
                'days_total': days_total, 'days_elapsed': days_elapsed,
                'pct': round(days_elapsed * 100 / days_total),
                'days_remaining': max((term.end_date - today).days, 0),
            }
        current_year = AcademicYear.objects.filter(is_current=True).first()
        setup = {
            'profile_complete': profile_complete,
            'profile_fields': profile_fields,
            'years': AcademicYear.objects.count(),
            'terms': Term.objects.count(),
            'current_year': current_year.name if current_year else None,
            'programmes': Program.objects.count(),
            'classes': classes_qs.count(),
            'active_classes': classes_qs.filter(is_active=True).count(),
            'subjects': Subject.objects.count(),
            'periods': Period.objects.count(),
            'grade_bands': GradeType.objects.count(),
            'fee_items': FeeItem.objects.count(),
            'active_fee_items': FeeItem.objects.filter(is_active=True).count(),
            'total_capacity': capacity_total,
            'enrolled_active': total_active,
            'capacity_utilization_pct': _rate(total_active, capacity_total, 0),
            'term_progress': term_progress,
            'programmes_breakdown': programme_rows,
        }

        # ---------- notice board ----------
        announcements = Announcement.objects.all()
        ann_status_counts = Counter(announcements.values_list('status', flat=True))
        ann_visibility_counts = Counter(announcements.values_list('visibility', flat=True))
        ann_category_counts = Counter(announcements.values_list('category', flat=True))
        visibility_labels = dict(Announcement._meta.get_field('visibility').choices)
        category_labels = dict(Announcement._meta.get_field('category').choices)
        status_labels = dict(Announcement._meta.get_field('status').choices)
        ann_by_visibility = [{'key': key, 'label': label, 'count': ann_visibility_counts.get(key, 0)}
                             for key, label in Announcement._meta.get_field('visibility').choices]
        ann_by_category = [{'key': key, 'label': category_labels.get(key, key), 'count': count}
                           for key, count in ann_category_counts.most_common()]
        ann_daily_rows = (announcements.filter(published_at__date__gte=today - timedelta(days=13), published_at__isnull=False)
                          .annotate(d=TruncDate('published_at')).values('d').annotate(n=Count('id')))
        ann_daily_map = {r['d']: r['n'] for r in ann_daily_rows if r['d']}
        ann_daily = []
        for i in range(13, -1, -1):
            d = today - timedelta(days=i)
            ann_daily.append({'date': d.isoformat(), 'label': d.strftime('%d %b'), 'short': d.strftime('%d'), 'count': ann_daily_map.get(d, 0)})
        ann_month_rows = (announcements.filter(published_at__isnull=False, published_at__date__gte=_month_starts(6)[0])
                          .annotate(m=TruncMonth('published_at')).values('m').annotate(n=Count('id')))
        ann_month_map = {(r['m'].year, r['m'].month): r['n'] for r in ann_month_rows if r['m']}
        ann_monthly = [{'key': d.strftime('%Y-%m'), 'label': d.strftime('%b %Y'), 'short': d.strftime('%b'),
                        'count': ann_month_map.get((d.year, d.month), 0)} for d in _month_starts(6)]
        recent_announcements = [{
            'id': a.id, 'title': a.title, 'category': a.category,
            'category_display': category_labels.get(a.category, a.category),
            'visibility': a.visibility, 'visibility_display': visibility_labels.get(a.visibility, a.visibility),
            'status': a.status, 'status_display': status_labels.get(a.status, a.status),
            'is_pinned': a.is_pinned,
            'published_at': a.published_at.isoformat() if a.published_at else None,
            'created_at': a.created_at.isoformat() if a.created_at else None,
        } for a in announcements.select_related().order_by('-is_pinned', '-published_at', '-created_at')[:6]]
        notice_board = {
            'total': announcements.count(),
            'published': ann_status_counts.get('published', 0),
            'draft': ann_status_counts.get('draft', 0),
            'archived': ann_status_counts.get('archived', 0),
            'pinned': announcements.filter(is_pinned=True).count(),
            'published_this_month': announcements.filter(published_at__date__gte=month_start).count(),
            'expiring_soon': announcements.filter(status='published', expires_at__isnull=False,
                                                  expires_at__gte=now, expires_at__lte=now + timedelta(days=14)).count(),
            'by_visibility': ann_by_visibility,
            'by_category': ann_by_category,
            'audience': {
                'everyone': ann_visibility_counts.get('all', 0),
                'parents_students': ann_visibility_counts.get('parents', 0) + ann_visibility_counts.get('class', 0),
                'staff_only': ann_visibility_counts.get('staff', 0),
                'classes': ann_visibility_counts.get('class', 0),
            },
            'daily': ann_daily,
            'monthly': ann_monthly,
            'recent': recent_announcements,
        }

        # ---------- billing / fees ----------
        billing = None
        bill_items = None
        scholarships = None
        if can_fees:
            payments = _campus_payments(Payment.objects.filter(status='completed'), cid)
            invoices_all = _campus_invoices(Invoice.objects.all(), cid)
            billed_qs = invoices_all.exclude(status__in=['draft', 'cancelled'])
            inv_agg = billed_qs.aggregate(billed=Sum('total_amount'), paid=Sum('amount_paid'), n=Count('id'))
            billed = _dec(inv_agg['billed'])
            collected = _dec(inv_agg['paid'])
            outstanding = billed - collected
            invoice_count = inv_agg['n'] or 0
            by_status = Counter(billed_qs.values_list('status', flat=True))
            overdue_qs = billed_qs.filter(Q(status='overdue') | Q(status__in=['issued', 'partial'], due_date__lt=today))
            ov_agg = overdue_qs.aggregate(total=Sum('total_amount'), paid=Sum('amount_paid'), n=Count('id'))
            overdue_amount = _dec(ov_agg['total']) - _dec(ov_agg['paid'])
            overdue_count = ov_agg['n'] or 0
            draft_count = invoices_all.filter(status='draft').count()
            cancelled_count = invoices_all.filter(status='cancelled').count()

            term_payments = payments.filter(paid_at__date__range=(term.start_date, term.end_date)) if term else payments.none()
            periods = {
                'today': {**_payment_period(payments.filter(paid_at__date=today)), 'label': 'Today'},
                'week': {**_payment_period(payments.filter(paid_at__date__gte=week_start, paid_at__date__lte=today)),
                         'label': 'This week', 'start': week_start.isoformat()},
                'month': {**_payment_period(payments.filter(paid_at__date__gte=month_start)), 'label': 'This month', 'start': month_start.isoformat()},
                'term': ({**_payment_period(term_payments), 'label': f'{term.get_name_display()} · {term.academic_year.name}',
                          'start': term.start_date.isoformat(), 'end': term.end_date.isoformat()} if term else None),
            }
            daily = _daily_payments(payments, 14)
            weekly = _weekly_payments(payments, 8)
            monthly = _monthly_payments(payments, 6)

            by_term = []
            for t in Term.objects.select_related('academic_year').order_by('start_date'):
                inv_t = _campus_invoices(Invoice.objects.filter(term=t), cid).exclude(status__in=['draft', 'cancelled'])
                agg_t = inv_t.aggregate(billed=Sum('total_amount'), paid=Sum('amount_paid'), n=Count('id'))
                pay_t = payments.filter(paid_at__date__range=(t.start_date, t.end_date)).aggregate(total=Sum('amount'), n=Count('id'))
                b_t = _dec(agg_t['billed'])
                c_t = _dec(agg_t['paid'])
                by_term.append({
                    'id': t.id, 'name': f'{t.get_name_display()} · {t.academic_year.name}',
                    'short': t.get_name_display(), 'is_current': t.is_current,
                    'start_date': t.start_date.isoformat(), 'end_date': t.end_date.isoformat(),
                    'billed': _num(b_t), 'collected': _num(c_t), 'outstanding': _num(b_t - c_t),
                    'income': _num(pay_t['total']), 'payments': pay_t['n'] or 0,
                    'invoices': agg_t['n'] or 0, 'collection_rate': _rate(c_t, b_t, 0),
                })

            income = {
                'today': periods['today']['amount'],
                'week': periods['week']['amount'],
                'month': periods['month']['amount'],
                'term': periods['term']['amount'] if periods['term'] else 0,
                'by_method_today': _method_rows(payments.filter(paid_at__date=today)),
                'by_method_month': _method_rows(payments.filter(paid_at__date__gte=month_start)),
                'by_method_term': _method_rows(term_payments),
                'by_category_month': _category_income(payments.filter(paid_at__date__gte=month_start)),
                'by_category_term': _category_income(term_payments),
            }

            # Expenses by period + latest expenses (consolidated from the old Accounts overview)
            try:
                from finance.models import Expense
                exp_qs = Expense.objects.filter(status='approved')
                def _exp_sum(qs):
                    r = qs.aggregate(total=Sum('amount'), n=Count('id'))
                    return {'amount': _num(_dec(r['total'])), 'count': r['n'] or 0}
                e_today = _exp_sum(exp_qs.filter(date=today))
                e_week = _exp_sum(exp_qs.filter(date__gte=week_start, date__lte=today))
                e_month = _exp_sum(exp_qs.filter(date__gte=month_start))
                e_term = _exp_sum(exp_qs.filter(date__range=(term.start_date, term.end_date))) if term else {'amount': 0, 'count': 0}
                latest_expenses = [
                    {'id': e.id, 'date': e.date.isoformat(),
                     'type': e.expense_type.name if e.expense_type_id else 'Uncategorised',
                     'payee': e.paid_to or '', 'amount': _num(e.amount)}
                    for e in exp_qs.select_related('expense_type').order_by('-date', '-id')[:6]
                ]
                expenses = {
                    'periods': {
                        'today': {**e_today, 'label': 'Today'},
                        'week': {**e_week, 'label': 'This week'},
                        'month': {**e_month, 'label': 'This month'},
                        'term': {**e_term, 'label': 'This term'} if term else None,
                    },
                    'latest': latest_expenses,
                }
            except Exception:
                expenses = {'periods': {}, 'latest': []}

            billing = {
                'summary': {
                    'billed': _num(billed), 'collected': _num(collected), 'outstanding': _num(outstanding),
                    'collection_rate': _rate(collected, billed, 0), 'invoices': invoice_count,
                    'by_status': dict(by_status), 'draft_count': draft_count, 'cancelled_count': cancelled_count,
                    'overdue_count': overdue_count, 'overdue_amount': _num(overdue_amount),
                    'collected_today': periods['today']['amount'],
                },
                'periods': periods,
                'daily': daily, 'weekly': weekly, 'monthly': monthly, 'by_term': by_term,
                'income': income,
                'expenses': expenses,
            }

            fee_items = FeeItem.objects.all()
            cat_labels = dict(FeeItem._meta.get_field('category').choices)
            cat_map = {}
            catalog_total = Decimal('0')
            for item in fee_items:
                entry = cat_map.setdefault(item.category, {
                    'key': item.category, 'label': cat_labels.get(item.category, item.category),
                    'count': 0, 'active': 0, 'catalog_total': Decimal('0'),
                })
                entry['count'] += 1
                if item.is_active:
                    entry['active'] += 1
                entry['catalog_total'] += _dec(item.amount)
                catalog_total += _dec(item.amount)
            bill_items = {
                'total': fee_items.count(),
                'active': fee_items.filter(is_active=True).count(),
                'inactive': fee_items.filter(is_active=False).count(),
                'class_specific': fee_items.exclude(school_class=None).count(),
                'general': fee_items.filter(school_class=None).count(),
                'catalog_total': _num(catalog_total),
                'by_category': sorted(
                    [{'key': e['key'], 'label': e['label'], 'count': e['count'], 'active': e['active'],
                      'catalog_total': _num(e['catalog_total'])} for e in cat_map.values()],
                    key=lambda x: (-x['count'], x['label']),
                ),
            }
            scholarship_rows = list(students.exclude(fee_category='').exclude(fee_category__iexact='Standard')
                                    .select_related('school_class').order_by('full_name'))
            scholarships = {
                'count': len(scholarship_rows),
                'standard': standard_count,
                'categories': [{'label': r['label'], 'count': r['count']} for r in fee_categories
                               if r['label'] and r['label'].lower() != 'standard'],
                'students': [{
                    'id': s.id, 'name': s.full_name, 'admission_no': s.admission_no,
                    'class_name': s.school_class.name if s.school_class else None,
                    'fee_category': s.fee_category,
                } for s in scholarship_rows[:12]],
            }

        # ---------- enquiries (admissions managers only) ----------
        enquiries = None
        enq_status_counts = {}
        enq_open = 0
        if can_admin:
            enq_all = Enquiry.objects.all()
            enq_status_counts = Counter(enq_all.values_list('status', flat=True))
            enq_status_labels = dict(Enquiry._meta.get_field('status').choices)
            enq_by_status = [{'key': key, 'label': label, 'count': enq_status_counts.get(key, 0)}
                             for key, label in Enquiry._meta.get_field('status').choices]
            enq_total = enq_all.count()
            enq_open = sum(enq_status_counts.get(k, 0) for k in ('new', 'contacted', 'assessment', 'offered'))
            enq_enrolled = enq_status_counts.get('enrolled', 0)
            source_counts = Counter(((s or '').strip() or 'Not recorded') for s in enq_all.values_list('source', flat=True))
            class_counts = Counter(((s or '').strip() or 'Not specified') for s in enq_all.values_list('desired_class', flat=True))
            enq_month_rows = (enq_all.filter(created_at__date__gte=_month_starts(6)[0])
                              .annotate(m=TruncMonth('created_at')).values('m').annotate(n=Count('id')))
            enq_month_map = {(r['m'].year, r['m'].month): r['n'] for r in enq_month_rows if r['m']}
            enq_monthly = [{'key': d.strftime('%Y-%m'), 'label': d.strftime('%b %Y'), 'short': d.strftime('%b'),
                            'count': enq_month_map.get((d.year, d.month), 0)} for d in _month_starts(6)]
            recent_enquiries = [{
                'id': e.id, 'student_name': e.student_name, 'parent_name': e.parent_name,
                'desired_class': e.desired_class, 'source': e.source or '—',
                'status': e.status, 'status_display': enq_status_labels.get(e.status, e.status),
                'created_at': e.created_at.isoformat() if e.created_at else None,
            } for e in enq_all.order_by('-created_at')[:6]]
            visitors = VisitorLog.objects.all()
            enquiries = {
                'total': enq_total, 'open': enq_open, 'new': enq_status_counts.get('new', 0),
                'contacted': enq_status_counts.get('contacted', 0),
                'assessment': enq_status_counts.get('assessment', 0),
                'offered': enq_status_counts.get('offered', 0),
                'enrolled': enq_enrolled, 'declined': enq_status_counts.get('declined', 0),
                'closed': enq_status_counts.get('closed', 0),
                'new_this_week': enq_all.filter(created_at__date__gte=week_start).count(),
                'new_this_month': enq_all.filter(created_at__date__gte=month_start).count(),
                'conversion_rate': _rate(enq_enrolled, enq_total, 0),
                'by_status': enq_by_status,
                'by_source': [{'label': k, 'count': v} for k, v in source_counts.most_common(8)],
                'by_class': [{'label': k, 'count': v} for k, v in class_counts.most_common(8)],
                'monthly': enq_monthly,
                'recent': recent_enquiries,
                'visitors': {
                    'total': visitors.count(),
                    'today': visitors.filter(arrived_at__date=today).count(),
                    'this_month': visitors.filter(arrived_at__date__gte=month_start).count(),
                    'on_site': visitors.filter(departed_at__isnull=True).count(),
                },
            }

        # ---------- HR / staff ----------
        hr = None
        if can_hr:
            profiles = _campus_staff(StaffProfile.objects.select_related('user', 'department'), cid)
            prof_status_counts = Counter(profiles.values_list('status', flat=True))
            prof_status_labels = dict(StaffProfile._meta.get_field('status').choices)
            staff_by_status = [{'key': key, 'label': label, 'count': prof_status_counts.get(key, 0)}
                               for key, label in StaffProfile._meta.get_field('status').choices]
            role_labels = dict(User._meta.get_field('role').choices)
            staff_role_keys = ['superadmin', 'head', 'admin', 'bursar', 'teacher']
            role_counts = Counter(User.objects.filter(role__in=staff_role_keys).values_list('role', flat=True))
            staff_by_role = [{'key': key, 'label': role_labels.get(key, key.title()), 'count': role_counts.get(key, 0)}
                             for key in staff_role_keys] + [
                {'key': k, 'label': role_labels.get(k, k.title()), 'count': v}
                for k, v in role_counts.items() if k not in staff_role_keys
            ]
            dept_counts = Counter((d or 'Unassigned') for d in profiles.values_list('department__name', flat=True))
            staff_by_department = [{'label': k, 'count': v} for k, v in dept_counts.most_common()]
            leave_qs = LeaveRequest.objects.all()
            if cid:
                leave_qs = leave_qs.filter(Q(staff__campus_id=cid) | Q(staff__campus__isnull=True))
            leave_counts = Counter(leave_qs.values_list('status', flat=True))
            leave_labels = dict(LeaveRequest._meta.get_field('status').choices)
            leave_by_status = [{'key': key, 'label': label, 'count': leave_counts.get(key, 0)}
                               for key, label in LeaveRequest._meta.get_field('status').choices]
            salary_agg = profiles.filter(status='active').aggregate(total=Sum('monthly_salary'))
            last_payroll = PayrollRun.objects.order_by('-year', '-month').first()
            recent_joins = []
            for p in profiles.order_by('-date_joined', '-created_at')[:5]:
                joined = p.date_joined or (p.created_at.date() if p.created_at else None)
                recent_joins.append({
                    'id': p.id, 'name': p.user.full_name if p.user else '—',
                    'job_title': p.job_title or '—', 'department': p.department.name if p.department else 'Unassigned',
                    'status': p.status, 'status_display': prof_status_labels.get(p.status, p.status),
                    'joined': joined.isoformat() if joined else None,
                })
            hr = {
                'total_staff': profiles.count(),
                'active': prof_status_counts.get('active', 0),
                'on_leave': prof_status_counts.get('leave', 0),
                'exited': prof_status_counts.get('exited', 0),
                'by_status': staff_by_status,
                'by_role': staff_by_role,
                'by_department': staff_by_department,
                'pending_leave': leave_counts.get('pending', 0),
                'approved_leave': leave_counts.get('approved', 0),
                'rejected_leave': leave_counts.get('rejected', 0),
                'leave_total': sum(leave_counts.values()),
                'leave_by_status': leave_by_status,
                'on_leave_today': leave_qs.filter(status='approved', start_date__lte=today, end_date__gte=today).count(),
                'payroll_runs': PayrollRun.objects.count(),
                'latest_payroll': ({'period': f'{last_payroll.year}-{last_payroll.month:02d}',
                                    'total_gross': _num(last_payroll.total_gross)} if last_payroll else None),
                'monthly_payroll_total': _num(salary_agg['total']),
                'recent_joins': recent_joins,
            }

        # ---------- KPIs (kept compatible with the previous summary) ----------
        kpis = {
            'students_total': total_active,
            'students_new_this_month': new_this_month,
            'students_new_this_term': new_this_term,
            'income_today': billing['income']['today'] if billing else 0,
            'income_month': billing['income']['month'] if billing else 0,
            'income_term': billing['income']['term'] if billing else 0,
            'outstanding': billing['summary']['outstanding'] if billing else 0,
            'collection_pct': billing['summary']['collection_rate'] if billing else 0,
            'att_pct': attendance_30d['present_pct'],
            'enquiries_new': enq_status_counts.get('new', 0) if can_admin else 0,
            'enquiries_contacted': enq_status_counts.get('contacted', 0) if can_admin else 0,
            'enquiries_open': enq_open if can_admin else 0,
            'active_staff': hr['active'] if hr else 0,
            'on_leave': hr['on_leave'] if hr else 0,
            'overdue_count': billing['summary']['overdue_count'] if billing else 0,
            'overdue_amount': billing['summary']['overdue_amount'] if billing else 0,
            'scholarships': scholarships['count'] if scholarships else 0,
            'announcements_published': notice_board['published'],
            'announcements_draft': notice_board['draft'],
            'pending_leave': hr['pending_leave'] if hr else 0,
        }

        # ---------- intelligence / insights ----------
        priority = {'danger': 0, 'warn': 1, 'info': 2, 'good': 3}
        insights = []

        def add_insight(tone, icon, title, detail, link=None, link_label=None):
            insights.append({'tone': tone, 'icon': icon, 'title': title, 'detail': detail,
                             'link': link, 'link_label': link_label})

        if not term:
            add_insight('danger', 'fa-calendar-xmark', 'No current term is set',
                        'Billing, attendance and exams need a current term before they can report correctly.',
                        '/settings', 'Open settings')
        if profile_complete < 100:
            missing = [f['label'] for f in profile_fields if not f['done']]
            add_insight('info', 'fa-school', f'School profile is {profile_complete}% complete',
                        'Still missing: ' + ', '.join(missing[:4]) + ('…' if len(missing) > 4 else '') + '.',
                        '/settings', 'Complete profile')
        if unassigned:
            add_insight('warn', 'fa-user-group', f'{unassigned} active student{"s" if unassigned != 1 else ""} without a class',
                        'Assign them to a class so registers, bills and results line up correctly.',
                        '/students', 'Open students')
        if att_today_total and attendance_today['present_pct'] < 85:
            add_insight('warn', 'fa-clipboard-check', f'Attendance today is {attendance_today["present_pct"]}%',
                        f'{att_today_total} student{"s" if att_today_total != 1 else ""} marked so far today.',
                        '/attendance', 'Open register')
        elif not att_today_total:
            add_insight('info', 'fa-clipboard-check', 'No attendance has been marked today',
                        'Take today’s register to keep attendance trends accurate.',
                        '/attendance', 'Take register')
        else:
            add_insight('good', 'fa-clipboard-check', f'Attendance today is {attendance_today["present_pct"]}%',
                        f'{att_today_total} student{"s" if att_today_total != 1 else ""} marked today.',
                        '/attendance', 'View attendance')

        if billing:
            s = billing['summary']
            if s['outstanding'] > 0:
                tone = 'danger' if s['collection_rate'] < 50 else ('warn' if s['collection_rate'] < 80 else 'info')
                add_insight(tone, 'fa-hand-holding-dollar',
                            f'{s["collection_rate"]:.0f}% of billed fees collected',
                            f'GHS {s["outstanding"]:,.2f} outstanding across {s["invoices"]} invoice{"s" if s["invoices"] != 1 else ""}.',
                            '/billing', 'Open billing')
            if s['overdue_count']:
                add_insight('danger', 'fa-triangle-exclamation',
                            f'{s["overdue_count"]} invoice{"s" if s["overdue_count"] != 1 else ""} past due',
                            f'GHS {s["overdue_amount"]:,.2f} is overdue and needs follow-up.',
                            '/billing?status=overdue', 'Review overdue')
            if s['draft_count']:
                add_insight('info', 'fa-file-invoice', f'{s["draft_count"]} draft invoice{"s" if s["draft_count"] != 1 else ""} not issued',
                            'Review and issue drafts so families can see their balances.',
                            '/billing?status=draft', 'Open drafts')
            if scholarships and scholarships['count']:
                add_insight('info', 'fa-award', f'{scholarships["count"]} student{"s" if scholarships["count"] != 1 else ""} on scholarship / fee concession',
                            ', '.join(f'{c["label"]} ({c["count"]})' for c in scholarships['categories']) + '.',
                            '/students', 'View students')

        if can_admin and enquiries:
            if enquiries['new']:
                add_insight('warn' if enquiries['new'] >= 5 else 'info', 'fa-inbox',
                            f'{enquiries["new"]} new enquir{"y" if enquiries["new"] == 1 else "ies"} awaiting first contact',
                            f'{enquiries["open"]} open enquiries in the admissions pipeline.',
                            '/enquiries', 'Open enquiries')
            if enquiries['total']:
                add_insight('info', 'fa-arrows-spin', f'Admissions conversion rate is {enquiries["conversion_rate"]:.0f}%',
                            f'{enquiries["enrolled"]} enrolled out of {enquiries["total"]} enquiries.',
                            '/enquiries', 'View pipeline')

        if can_hr and hr:
            if hr['pending_leave']:
                add_insight('warn', 'fa-plane-departure', f'{hr["pending_leave"]} leave request{"s" if hr["pending_leave"] != 1 else ""} pending',
                            'Approve or reject pending staff leave requests.',
                            '/hr', 'Open leave')
            if hr['on_leave']:
                add_insight('info', 'fa-user-clock', f'{hr["on_leave"]} staff member{"s" if hr["on_leave"] != 1 else ""} on leave',
                            f'{hr["active"]} active staff currently on duty.',
                            '/hr', 'Open staff & HR')

        if can_admin:
            try:
                from api.views.system import BACKUP_STALE_HOURS, list_backups
                latest = next(iter(list_backups()), None)
                if latest is None:
                    add_insight('warn', 'fa-box-archive', 'No backup has been taken yet',
                                'Take a backup now so the school\'s records can be restored if the computer fails.',
                                '/settings?tab=system', 'Back up now')
                else:
                    from datetime import datetime as _dt
                    age_h = (_dt.now() - latest['_taken']).total_seconds() / 3600
                    if age_h > BACKUP_STALE_HOURS:
                        add_insight('warn', 'fa-box-archive', f'Last backup was {int(age_h // 24)} days ago',
                                    'Take a backup now, or set up the daily backup from NISDAS.bat.',
                                    '/settings?tab=system', 'Back up now')
            except Exception:
                pass

        if notice_board['draft']:
            add_insight('info', 'fa-bullhorn', f'{notice_board["draft"]} announcement{"s" if notice_board["draft"] != 1 else ""} in draft',
                        'Publish or archive drafts to keep the notice board fresh.',
                        '/news', 'Open announcements')

        insights.sort(key=lambda i: priority.get(i['tone'], 9))
        if not insights:
            insights.append({'tone': 'good', 'icon': 'fa-circle-check', 'title': 'Everything looks healthy',
                             'detail': 'No alerts to act on right now.', 'link': None, 'link_label': None})

        return Response({
            'generated_at': now.isoformat(),
            'school': {
                'name': school.name if school else 'NISDAS',
                'short_name': school.short_name if school else 'NISDAS',
                'motto': school.motto if school else '',
                'logo': school.logo.url if school and school.logo else None,
                'address': school.address if school else '',
                'phone': school.phone if school else '',
                'email': school.email if school else '',
                'website': school.website if school else '',
                'headmaster_name': school.headmaster_name if school else '',
                'established': school.established if school else None,
                'country': school.country if school else 'Ghana',
                'currency': school.currency if school else 'GHS',
                'currency_symbol': school.currency_symbol if school else '₵',
                'timezone_name': school.timezone_name if school else 'Africa/Accra',
                'sms_sender_id': school.sms_sender_id if school else '',
                'sms_provider': school.sms_provider if school else '',
            },
            'current_term': current_term,
            'permissions': {
                'can_see_fees': can_fees,
                'can_manage_staff': can_hr,
                'is_school_admin': can_admin,
                'can_see_academics': can_academics,
            },
            'kpis': kpis,
            'insights': insights[:8],
            'setup': setup,
            'students': {
                'total': total_all,
                'active': total_active,
                'inactive': total_all - total_active,
                'new_this_month': new_this_month,
                'new_this_term': new_this_term,
                'unassigned': unassigned,
                'by_gender': by_gender,
                'by_stage': by_stage,
                'by_class': class_rows,
                'by_programme': programme_rows,
                'admission_trend': admission_trend,
                'attendance_30d': attendance_30d,
                'attendance_today': attendance_today,
                'fee_categories': fee_categories,
            },
            'billing': billing,
            'bill_items': bill_items,
            'scholarships': scholarships,
            'income': billing['income'] if billing else None,
            'notice_board': notice_board,
            'enquiries': enquiries,
            'hr': hr,
        })
