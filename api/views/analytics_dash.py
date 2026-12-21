"""Intelligent & Analytics Dashboard.

One endpoint per dashboard (overview, school settings, students, fee
payments, bill items & scholarships, notice board, income, enquiries, staff &
HR). Every figure is counted from the school's own records; nothing is
sampled or estimated.

    GET /analytics/dashboard/                     -> filters + the dashboards this user may open
    GET /analytics/dashboard/<section>/           -> that dashboard's figures
    GET /analytics/dashboard/<section>/?file=xlsx -> the same figures as Excel / PDF / Word / CSV

Query values: term=<id> (default: the current term), range=term|30d|7d
(the window used for "in this period" counts), period=day|week|month|term
(the fee and notice charts).

Access: the whole area needs the Analytics module (ModuleGate on ^analytics/).
Each dashboard also needs the module its data comes from, so a role never
sees figures it could not open in the module itself:
fees and bill items = Fees & billing, income = Accounts, notices = News,
enquiries = Enquiries, staff = Staff & HR.
"""
from collections import Counter, OrderedDict, defaultdict
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Q, Sum
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import CanViewAnalytics
from api.scoping import request_campus_id

Z = Decimal('0')

SECTIONS = OrderedDict([
    # key: (label, hint, module needed besides analytics or None)
    ('overview', ('Overview', 'All dashboards at a glance', None)),
    ('settings', ('School settings', 'Setup & configuration', None)),
    ('students', ('Students', 'Enrolment & attendance', None)),
    ('fees', ('Bill / fees payments', 'Day · week · month · term', 'billing')),
    ('bills', ('Bill items & scholarships', 'Charges and awards', 'billing')),
    ('notices', ('Notice board', 'Staff, students & parents', 'news')),
    ('income', ('Income & expenses', 'Income, expenses and net', 'finance')),
    ('enquiries', ('Enquiries manager', 'Leads & conversion', 'enquiries')),
    ('staff', ('Staff / HR', 'Active, stopped & roles', 'hr')),
])

STAFF_ROLES = ('superadmin', 'head', 'admin', 'bursar', 'teacher')


def _allowed(user, key):
    module = SECTIONS[key][2]
    return module is None or user.can_access(module)


def _m(v):
    """Money as a plain number with two decimals."""
    return float(Decimal(v or 0).quantize(Decimal('0.01')))


def _local_date(dt):
    return timezone.localtime(dt).date() if timezone.is_aware(dt) else dt.date()


def _pct(part, whole):
    return round(float(part) * 100 / float(whole)) if whole else 0


# ------------------------------------------------------------------ context
class Ctx:
    """The filters of one request: term, window and chart period."""

    def __init__(self, request):
        from schoolsettings.models import Term
        self.request = request
        self.user = request.user
        self.today = timezone.localdate()
        p = request.query_params
        self.term = None
        tid = p.get('term')
        if tid and str(tid).isdigit():
            self.term = Term.objects.select_related('academic_year').filter(pk=int(tid)).first()
        if not self.term:
            self.term = (Term.objects.select_related('academic_year').filter(is_current=True).first()
                         or Term.objects.select_related('academic_year')
                         .filter(start_date__lte=self.today).order_by('-start_date').first()
                         or Term.objects.select_related('academic_year').order_by('-start_date').first())
        self.range = p.get('range') if p.get('range') in ('term', '30d', '7d') else 'term'
        self.period = p.get('period') if p.get('period') in ('day', 'week', 'month', 'term') else 'month'
        # The day the dashboards are "as at": today in a running term, the
        # term's last day for a past term, its first day for a future one.
        if self.term:
            # the current term runs on until the next one is made current (vacation included)
            last = max(self.term.end_date, self.today) if self.term.is_current else self.term.end_date
            self.anchor = min(max(self.today, self.term.start_date), last)
            self.term_start, self.term_end = self.term.start_date, self.anchor
        else:
            self.anchor = self.today
            self.term_start, self.term_end = self.today.replace(day=1), self.today
        if self.range == '7d':
            self.d1, self.d2 = self.anchor - timedelta(days=6), self.anchor
        elif self.range == '30d':
            self.d1, self.d2 = self.anchor - timedelta(days=29), self.anchor
        else:
            self.d1, self.d2 = self.term_start, self.term_end
        self.campus_id = request_campus_id(request)
        self.prev_term = None
        if self.term:
            self.prev_term = (Term.objects.select_related('academic_year')
                              .filter(start_date__lt=self.term.start_date).order_by('-start_date').first())

    @property
    def range_label(self):
        return {'term': 'This term', '30d': 'Last 30 days', '7d': 'Last 7 days'}[self.range]

    def term_label(self, t=None):
        t = t or self.term
        return f'{t.get_name_display()} {t.academic_year.name}' if t else 'No term set up'

    def students(self):
        from students.models import Student
        qs = Student.objects.all()
        if self.campus_id:
            qs = qs.filter(Q(campus_id=self.campus_id) | Q(campus__isnull=True, school_class__campus_id=self.campus_id))
        return qs


def _buckets(ctx, period):
    """[(label, start_date, end_date)] for a chart period, ending at the anchor day."""
    a = ctx.anchor
    if period == 'day':
        return [('day', a, a)]
    if period == 'week':
        start = a - timedelta(days=a.weekday())
        return [((start + timedelta(days=i)).strftime('%a'), start + timedelta(days=i), start + timedelta(days=i))
                for i in range(7)]
    if period == 'month':
        first = a.replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        out, s, n = [], first, 1
        while s < nxt:
            e = min(s + timedelta(days=6), nxt - timedelta(days=1))
            out.append((f'Week {n}', s, e)); s = e + timedelta(days=1); n += 1
        return out
    # term: one bucket per calendar month of the term
    s, e = ctx.term_start, (max(ctx.term.end_date, ctx.anchor) if ctx.term else ctx.today)
    out, cur = [], s.replace(day=1)
    while cur <= e:
        nxt = (cur + timedelta(days=32)).replace(day=1)
        out.append((cur.strftime('%b'), max(cur, s), min(nxt - timedelta(days=1), e)))
        cur = nxt
    return out


def _series(ctx, period, dated_values):
    """Sum (date or datetime, value) pairs into the buckets of `period`."""
    if period == 'day':
        # today by hour, 6 am to 8 pm (anything outside lands on the edges)
        hours = list(range(6, 21, 2))
        sums = defaultdict(Decimal)
        for when, v in dated_values:
            if isinstance(when, datetime):
                lt = timezone.localtime(when) if timezone.is_aware(when) else when
                if lt.date() != ctx.anchor:
                    continue
                h = max(6, min(20, lt.hour - lt.hour % 2))
                sums[h] += Decimal(v)
            elif when == ctx.anchor:
                sums[6] += Decimal(v)
        return [{'name': (f'{h % 12 or 12}{"am" if h < 12 else "pm"}'), 'value': float(sums[h])} for h in hours]
    out = []
    buckets = _buckets(ctx, period)
    sums = [Decimal(0)] * len(buckets)
    for when, v in dated_values:
        d = _local_date(when) if isinstance(when, datetime) else when
        for i, (_l, s, e) in enumerate(buckets):
            if s <= d <= e:
                sums[i] += Decimal(v); break
    for (label, _s, _e), total in zip(buckets, sums):
        out.append({'name': label, 'value': float(total)})
    return out


# ------------------------------------------------------------------ sections
def settings_section(ctx):
    from schoolsettings.models import SchoolProfile, AcademicYear, Term, Program, SchoolClass, Campus, GradeScale
    from timetable.models import Subject
    from operations.models import BoardingHouse, TransportRoute
    from billing.models import FeeItem
    from accounts.models import User
    from hr.models import Department
    profile = SchoolProfile.objects.first()
    year = AcademicYear.objects.filter(is_current=True).first()
    classes = SchoolClass.objects.filter(is_active=True)
    term = ctx.term
    days_total = days_done = 0
    if term:
        def weekdays(a, b):
            n, d = 0, a
            while d <= b:
                n += d.weekday() < 5; d += timedelta(days=1)
            return n
        days_total = weekdays(term.start_date, term.end_date)
        days_done = weekdays(term.start_date, min(ctx.today, term.end_date)) if ctx.today >= term.start_date else 0
    try:
        from finance.models import FinanceAccount
        accounts = FinanceAccount.objects.filter(is_active=True).count()
    except Exception:  # pragma: no cover
        accounts = 0
    checks = [
        ('General', 'School name & contact details', bool(profile and profile.name and (profile.phone or profile.email))),
        ('General', 'School logo', bool(profile and profile.logo)),
        ('General', 'Campuses', Campus.objects.filter(is_active=True).exists()),
        ('Academic', 'Current academic year', year is not None),
        ('Academic', 'Current term', Term.objects.filter(is_current=True).exists()),
        ('Academic', 'Programmes & classes', classes.exists()),
        ('Academic', 'Subjects', Subject.objects.exists()),
        ('Academic', 'Grading scale', GradeScale.objects.exists()),
        ('Finance', 'Fee items', FeeItem.objects.filter(is_active=True).exists()),
        ('Finance', 'Cash / bank / MoMo accounts', accounts > 0),
        ('Communication & HR', 'SMS sender ID', bool(profile and profile.sms_sender_id)),
        ('Communication & HR', 'HR departments', Department.objects.exists()),
    ]
    groups = OrderedDict()
    for g, label, ok in checks:
        groups.setdefault(g, []).append({'label': label, 'done': ok})
    done = sum(1 for c in checks if c[2])
    users = dict(User.objects.filter(is_active=True).values_list('role').annotate(n=Count('id')))
    return {
        'kpis': [
            {'key': 'year', 'label': 'Academic year', 'value': year.name if year else '—', 'text': True,
             'foot': ctx.term_label() if term else 'No current term'},
            {'key': 'classes', 'label': 'Classes', 'value': classes.count(),
             'foot': f'{Program.objects.filter(is_active=True).count()} programmes'},
            {'key': 'subjects', 'label': 'Subjects offered', 'value': Subject.objects.count()},
            {'key': 'days', 'label': 'School days this term', 'value': days_total,
             'foot': f'{days_done} elapsed · {max(0, days_total - days_done)} remaining' if term else 'No term'},
            {'key': 'houses', 'label': 'Boarding houses', 'value': BoardingHouse.objects.filter(is_active=True).count(),
             'foot': f'{TransportRoute.objects.filter(is_active=True).count()} bus routes'},
            {'key': 'capacity', 'label': 'Class places', 'value': sum(c.capacity or 0 for c in classes),
             'foot': 'Total capacity of active classes'},
            {'key': 'campuses', 'label': 'Campuses / branches', 'value': Campus.objects.filter(is_active=True).count()},
            {'key': 'complete', 'label': 'Settings complete', 'value': _pct(done, len(checks)), 'suffix': '%',
             'foot': f'{done} of {len(checks)} configured'},
        ],
        'checklist': [{'group': g, 'items': items, 'pct': _pct(sum(i['done'] for i in items), len(items))}
                      for g, items in groups.items()],
        'term_progress': {'total': days_total, 'done': days_done},
        'summary': [
            ['School', profile.name if profile else '—'],
            ['Head', (profile.headmaster_name if profile else '') or '—'],
            ['Assessment', profile.get_assessment_method_display() if profile else '—'],
            ['Terms this year', Term.objects.filter(academic_year=year).count() if year else 0],
            ['Current term', f'{ctx.term_label()} ({term.start_date:%d %b} – {term.end_date:%d %b %Y})' if term else '—'],
            ['Grading scales', GradeScale.objects.count()],
            ['Active fee items', FeeItem.objects.filter(is_active=True).count()],
            ['SMS provider', ((profile.sms_provider or '—') + (f' · sender {profile.sms_sender_id}' if profile and profile.sms_sender_id else '')) if profile else '—'],
        ],
        'users_by_role': [{'name': dict(User._meta.get_field('role').choices).get(r, r), 'value': n}
                          for r, n in sorted(users.items(), key=lambda x: -x[1])],
        'classes_by_programme': [{'name': p['program__name'], 'value': p['n']} for p in
                                 classes.values('program__name').annotate(n=Count('id')).order_by('program__level', 'program__name')],
    }


def students_section(ctx):
    from attendance.models import Record
    from operations.models import BoardingAllocation
    from schoolsettings.models import SchoolClass
    allq = ctx.students()
    active = allq.filter(is_active=True)
    total = active.count()
    gender = dict(active.values_list('gender').annotate(n=Count('id')))
    new = active.filter(admission_date__range=(ctx.d1, ctx.d2)).count()
    prev_new = None
    if ctx.prev_term:
        prev_new = allq.filter(admission_date__range=(ctx.prev_term.start_date, ctx.prev_term.end_date)).count()
    recs = Record.objects.filter(session__date=ctx.anchor)
    if ctx.campus_id:
        recs = recs.filter(session__school_class__campus_id=ctx.campus_id)
    rec_total = recs.count(); present = recs.filter(status__in=['P', 'L']).count()
    boarders = BoardingAllocation.objects.filter(is_active=True, student__in=active).values('student').distinct().count()
    by_class = []
    classes = SchoolClass.objects.filter(is_active=True).select_related('program').order_by('order', 'name')
    if ctx.campus_id:
        classes = classes.filter(campus_id=ctx.campus_id)
    counts = dict(active.values_list('school_class').annotate(n=Count('id')))
    for c in classes:
        by_class.append({'name': c.name, 'value': counts.get(c.id, 0), 'capacity': c.capacity})
    by_prog = defaultdict(int)
    for c in classes:
        by_prog[c.program.name if c.program_id else 'Other'] += counts.get(c.id, 0)
    # admissions per month over the term's months (or last 6 months)
    months = []
    start = (ctx.term.start_date if ctx.term else ctx.today).replace(day=1)
    start = min(start, (ctx.anchor.replace(day=1) - timedelta(days=150)).replace(day=1))
    cur = start
    while cur <= ctx.anchor:
        nxt = (cur + timedelta(days=32)).replace(day=1)
        months.append({'name': cur.strftime('%b %y'),
                       'value': allq.filter(admission_date__gte=cur, admission_date__lt=nxt).count()})
        cur = nxt
    ages = OrderedDict((k, 0) for k in ('Under 5', '5–7', '8–10', '11–13', '14–16', '17+', 'Not recorded'))
    for dob in active.values_list('date_of_birth', flat=True):
        if not dob:
            ages['Not recorded'] += 1; continue
        a = ctx.today.year - dob.year - ((ctx.today.month, ctx.today.day) < (dob.month, dob.day))
        k = 'Under 5' if a < 5 else '5–7' if a <= 7 else '8–10' if a <= 10 else '11–13' if a <= 13 else '14–16' if a <= 16 else '17+'
        ages[k] += 1
    houses = list(BoardingAllocation.objects.filter(is_active=True, student__in=active)
                  .values('house__name').annotate(n=Count('student', distinct=True)).order_by('-n'))
    regions = list(active.exclude(region='').values('region').annotate(n=Count('id')).order_by('-n')[:8])
    inactive = allq.filter(is_active=False).count()
    left = allq.filter(leaving_date__range=(ctx.d1, ctx.d2)).count()
    return {
        'kpis': [
            {'key': 'total', 'label': 'Total students', 'value': total,
             'foot': f'{gender.get("F", 0)} girls · {gender.get("M", 0)} boys'},
            {'key': 'new', 'label': 'New admissions', 'value': new, 'foot': ctx.range_label,
             'delta': (f'{new - prev_new:+d} vs last term' if prev_new is not None and ctx.range == 'term' else None)},
            {'key': 'attendance', 'label': 'Attendance today' if ctx.anchor == ctx.today else f'Attendance {ctx.anchor:%d %b}',
             'value': _pct(present, rec_total) if rec_total else None, 'suffix': '%',
             'foot': f'{present} present of {rec_total} marked' if rec_total else 'No register taken'},
            {'key': 'boarding', 'label': 'Boarding students', 'value': boarders, 'foot': f'{total - boarders} day students'},
            {'key': 'inactive', 'label': 'Inactive / left', 'value': inactive, 'foot': f'{left} left in this period'},
        ],
        'gender': [{'name': 'Girls', 'value': gender.get('F', 0)}, {'name': 'Boys', 'value': gender.get('M', 0)}],
        'by_class': by_class,
        'by_programme': [{'name': k, 'value': v} for k, v in by_prog.items()],
        'admissions_trend': months,
        'ages': [{'name': k, 'value': v} for k, v in ages.items() if k != 'Not recorded' or v],
        'houses': [{'name': h['house__name'], 'value': h['n']} for h in houses],
        'day_boarding': {'day': total - boarders, 'boarding': boarders},
        'regions': [{'name': r['region'], 'value': r['n']} for r in regions],
    }


def _fee_payments(ctx, d1=None, d2=None):
    from billing.models import Payment
    qs = Payment.objects.filter(status='completed').exclude(method='credit')
    if d1:
        qs = qs.filter(paid_at__date__gte=d1)
    if d2:
        qs = qs.filter(paid_at__date__lte=d2)
    if ctx.campus_id:
        qs = qs.filter(Q(invoice__student__campus_id=ctx.campus_id) |
                       Q(invoice__student__campus__isnull=True, invoice__student__school_class__campus_id=ctx.campus_id))
    return qs


def _term_invoices(ctx, term=None):
    from billing.models import Invoice
    term = term or ctx.term
    qs = Invoice.objects.exclude(status__in=['draft', 'cancelled'])
    qs = qs.filter(term=term) if term else qs.none()
    if ctx.campus_id:
        qs = qs.filter(Q(student__campus_id=ctx.campus_id) |
                       Q(student__campus__isnull=True, student__school_class__campus_id=ctx.campus_id))
    return qs


def fees_section(ctx):
    from billing.models import PAY_METHOD_CHOICES
    inv = _term_invoices(ctx)
    a = inv.aggregate(b=Sum('total_amount'), dsc=Sum('discount_amount'), p=Sum('amount_paid'), n=Count('student', distinct=True))
    # what families must pay: the bills less scholarships and discounts
    billed, paid = (a['b'] or Z) - (a['dsc'] or Z), a['p'] or Z
    owing_students = inv.filter(total_amount__gt=0).exclude(status='paid').values('student').distinct().count()
    outstanding = sum((max(Z, i.total_amount - i.discount_amount - i.amount_paid)
                       for i in inv.only('total_amount', 'discount_amount', 'amount_paid')), Z)
    # all fee cash received during the term (by day it came in)
    term_pays = list(_fee_payments(ctx, ctx.term_start, max(ctx.term.end_date, ctx.anchor) if ctx.term else ctx.today)
                     .values_list('paid_at', 'amount'))
    series = _series(ctx, ctx.period, term_pays)
    totals = {}
    for p in ('day', 'week', 'month', 'term'):
        b = _buckets(ctx, p)
        s, e = b[0][1], b[-1][2]
        totals[p] = float(sum((v for when, v in term_pays if s <= _local_date(when) <= e), Z)) if p != 'term' else \
            float(sum((v for _w, v in term_pays), Z))
    window = _fee_payments(ctx, ctx.d1, ctx.d2)
    names = dict(PAY_METHOD_CHOICES)
    methods = [{'name': names.get(r['method'], r['method']), 'key': r['method'], 'value': _m(r['t']), 'count': r['n']}
               for r in window.values('method').annotate(t=Sum('amount'), n=Count('id')).order_by('-t')]
    recent = []
    for p in window.select_related('invoice__student__school_class').order_by('-paid_at')[:12]:
        st = p.invoice.student
        recent.append({'student': st.full_name, 'class': st.school_class.name if st.school_class_id else '',
                       'amount': _m(p.amount), 'method': names.get(p.method, p.method), 'receipt': p.receipt_no,
                       'date': timezone.localtime(p.paid_at).strftime('%d %b %Y, %H:%M'),
                       'status': 'Paid in full' if p.invoice.status == 'paid' else 'Part-payment'})
    window_total = sum((m['value'] for m in methods), 0.0)
    status = dict(inv.values_list('status').annotate(n=Count('id')))
    return {
        'kpis': [
            {'key': 'billed', 'label': 'Total billed (term)', 'value': _m(billed), 'money': True,
             'foot': f'{a["n"] or 0} students billed · after discounts'},
            {'key': 'collected', 'label': 'Paid on term bills', 'value': _m(paid), 'money': True,
             'foot': f'{_pct(paid, billed)}% collection rate'},
            {'key': 'outstanding', 'label': 'Outstanding balance', 'value': _m(outstanding), 'money': True,
             'foot': f'{owing_students} students owing'},
            {'key': 'window', 'label': f'Received · {ctx.range_label.lower()}', 'value': window_total, 'money': True,
             'foot': f'{sum(m["count"] for m in methods)} payments'},
        ],
        'collection_rate': _pct(paid, billed),
        'series': series, 'period': ctx.period,
        'per': totals,
        'methods': methods,
        'invoice_status': [{'name': k.replace('_', ' ').capitalize(), 'value': v} for k, v in status.items()],
        'recent': recent,
    }


def bills_section(ctx):
    from billing.models import FeeItem, InvoiceLine, FeeDiscount, FEE_CATEGORY_CHOICES
    cats = dict(FEE_CATEGORY_CHOICES)
    items = FeeItem.objects.filter(is_active=True)
    inv = _term_invoices(ctx)
    lines = InvoiceLine.objects.filter(invoice__in=inv)
    by_item = defaultdict(lambda: {'value': Z, 'students': set()})
    by_cat = defaultdict(Decimal)
    for l in lines.select_related('fee_item').only('description', 'amount', 'quantity', 'invoice__student_id', 'fee_item__name', 'fee_item__category'):
        name = l.fee_item.name if l.fee_item_id else l.description
        v = l.amount * l.quantity
        by_item[name]['value'] += v
        by_item[name]['students'].add(l.invoice.student_id)
        by_cat[cats.get(l.fee_item.category, 'Other') if l.fee_item_id else 'Other'] += v
    gross = sum(by_cat.values(), Z)
    a = inv.aggregate(d=Sum('discount_amount'), s=Sum('sibling_discount'), b=Sum('total_amount'))
    sib = a['s'] or Z
    schol_value = (a['d'] or Z) - sib
    term_q = Q(term=ctx.term) | Q(term__isnull=True) if ctx.term else Q(term__isnull=True)
    awards = FeeDiscount.objects.filter(term_q)
    if ctx.campus_id:
        awards = awards.filter(Q(student__campus_id=ctx.campus_id) | Q(student__campus__isnull=True, student__school_class__campus_id=ctx.campus_id))
    active_awards = awards.filter(is_active=True, student__is_active=True)
    by_type = list(active_awards.values('name').annotate(n=Count('id')).order_by('-n')[:8])
    by_prog = list(active_awards.values('student__school_class__program__name').annotate(n=Count('student', distinct=True)).order_by('-n'))
    recipients = active_awards.values('student').distinct().count()
    top = sorted(by_item.items(), key=lambda kv: -kv[1]['value'])
    return {
        'kpis': [
            {'key': 'items', 'label': 'Active bill items', 'value': items.count(),
             'foot': f'{items.values("category").distinct().count()} categories · {items.filter(is_optional=True).count()} optional'},
            {'key': 'billed', 'label': 'Total billed value', 'value': _m(gross), 'money': True,
             'foot': f'Before discounts · {ctx.term_label()}'},
            {'key': 'awards', 'label': 'Scholarships awarded', 'value': active_awards.count(),
             'foot': f'{recipients} students · {awards.filter(is_active=False).count()} ended'},
            {'key': 'value', 'label': 'Scholarship value', 'value': _m(schol_value), 'money': True,
             'foot': f'{_pct(schol_value, gross)}% of billed fees'},
            {'key': 'sibling', 'label': 'Sibling discounts', 'value': _m(sib), 'money': True,
             'foot': f'{inv.filter(sibling_discount__gt=0).count()} bills'},
        ],
        'items': [{'name': k, 'students': len(v['students']), 'value': _m(v['value'])} for k, v in top],
        'categories': [{'name': k, 'value': _m(v)} for k, v in sorted(by_cat.items(), key=lambda kv: -kv[1])],
        'scholarship_types': [{'name': r['name'], 'value': r['n']} for r in by_type],
        'scholarship_levels': [{'name': r['student__school_class__program__name'] or 'No class', 'value': r['n']} for r in by_prog],
    }


def notices_section(ctx):
    from news.models import Announcement, VISIBILITY_CHOICES, CATEGORY_CHOICES
    vis, cats = dict(VISIBILITY_CHOICES), dict(CATEGORY_CHOICES)
    pub = Announcement.objects.filter(status='published', published_at__isnull=False)
    window = pub.filter(published_at__date__range=(ctx.d1, ctx.d2))
    now = timezone.now()
    live = pub.filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
    aud = dict(window.values_list('visibility').annotate(n=Count('id')))
    tot = window.count()
    today_n = pub.filter(published_at__date=ctx.anchor).count()
    dated = [(d, 1) for d in pub.filter(published_at__date__gte=ctx.term_start - timedelta(days=31))
             .values_list('published_at', flat=True)]
    period = ctx.period if ctx.period != 'day' else 'week'
    # notice chart: per day (this week), per week (this month) or per month (term)
    nmap = {'week': 'week', 'month': 'month', 'term': 'term'}
    series = _series(ctx, nmap.get(period, 'week'), dated)
    for_students = aud.get('students', 0) + aud.get('parents', 0)
    recent = []
    for a in pub.order_by('-published_at')[:12]:
        recent.append({'title': a.title, 'audience': vis.get(a.visibility, a.visibility),
                       'category': cats.get(a.category, a.category), 'pinned': a.is_pinned,
                       'date': timezone.localtime(a.published_at).strftime('%d %b %Y'),
                       'live': a.expires_at is None or a.expires_at > now})
    return {
        'kpis': [
            {'key': 'total', 'label': f'Notices · {ctx.range_label.lower()}', 'value': tot, 'foot': f'{today_n} posted on {ctx.anchor:%d %b}'},
            {'key': 'students', 'label': 'For students / families', 'value': for_students,
             'foot': f'{_pct(for_students, tot)}% of notices'},
            {'key': 'staff', 'label': 'For staff', 'value': aud.get('staff', 0), 'foot': f'{_pct(aud.get("staff", 0), tot)}% of notices'},
            {'key': 'live', 'label': 'Live on the board now', 'value': live.count(),
             'foot': f'{pub.filter(is_pinned=True).count()} pinned · {Announcement.objects.filter(status="draft").count()} drafts'},
        ],
        'series': series, 'period': period,
        'audiences': [{'name': vis.get(k, k), 'value': v} for k, v in sorted(aud.items(), key=lambda kv: -kv[1])],
        'categories': [{'name': cats.get(r['category'], r['category']), 'value': r['n']}
                       for r in window.values('category').annotate(n=Count('id')).order_by('-n')],
        'recent': recent,
    }


def _income_lines(d1, d2):
    """(date, type name, amount) for every kind of money received, cash basis."""
    from finance.ledger import fee_cash_lines
    from finance.models import Income, CanteenCollection
    out = [(d, label, amt) for d, label, amt, _m2 in fee_cash_lines(d1, d2)]
    for e in Income.objects.filter(date__range=(d1, d2)).select_related('income_type').only('date', 'amount', 'income_type__name'):
        out.append((e.date, e.income_type.name, e.amount))
    for c in CanteenCollection.objects.filter(date__range=(d1, d2)).only('date', 'amount'):
        out.append((c.date, 'Canteen / feeding', c.amount))
    return out


def _expense_lines(d1, d2):
    """(date, type name, amount, payee) for every approved expense, cash basis."""
    from finance.models import Expense
    out = []
    qs = (Expense.objects.filter(status='approved', date__range=(d1, d2))
          .select_related('expense_type').only('date', 'amount', 'paid_to', 'expense_type__name'))
    for e in qs:
        out.append((e.date, (e.expense_type.name if e.expense_type_id else 'Uncategorised'), e.amount, e.paid_to or ''))
    return out


def income_section(ctx):
    a = ctx.anchor
    wk = a - timedelta(days=a.weekday())
    mo = a.replace(day=1)
    t1, t2 = ctx.term_start, (max(ctx.term.end_date, a) if ctx.term else a)
    lines = _income_lines(min(t1, mo, wk, a - timedelta(days=1)), max(t2, a))
    elines = _expense_lines(min(t1, mo, wk, a - timedelta(days=1)), max(t2, a))
    s = lambda f: float(sum((v for d, _l, v in lines if f(d)), Z))
    se = lambda f: float(sum((v for d, _l, v, _p in elines if f(d)), Z))
    today = s(lambda d: d == a); yday = s(lambda d: d == a - timedelta(days=1))
    week = s(lambda d: wk <= d <= a); month = s(lambda d: mo <= d <= a)
    term_total = s(lambda d: t1 <= d <= t2)
    e_today = se(lambda d: d == a); e_week = se(lambda d: wk <= d <= a)
    e_month = se(lambda d: mo <= d <= a); e_term = se(lambda d: t1 <= d <= t2)
    win = [(d, l, v) for d, l, v in lines if ctx.d1 <= d <= ctx.d2]
    ewin = [(d, l, v, p) for d, l, v, p in elines if ctx.d1 <= d <= ctx.d2]
    types = defaultdict(Decimal)
    for _d, l, v in win:
        types[l] += v
    etypes = defaultdict(Decimal)
    for _d, l, v, _p in ewin:
        etypes[l] += v
    win_total = sum(types.values(), Z)
    ewin_total = sum(etypes.values(), Z)
    # month by month: this term vs the previous term, matched by month number in the term
    monthly, prev_total = [], None
    tb = _buckets(ctx, 'term')
    prev_b = []
    if ctx.prev_term:
        pt = ctx.prev_term
        cur = pt.start_date.replace(day=1)
        while cur <= pt.end_date:
            nxt = (cur + timedelta(days=32)).replace(day=1)
            prev_b.append((cur.strftime('%b'), max(cur, pt.start_date), min(nxt - timedelta(days=1), pt.end_date)))
            cur = nxt
        plines = _income_lines(pt.start_date, pt.end_date)
        prev_total = float(sum((v for _d, _l, v in plines), Z))
    else:
        plines = []
    for i, (label, b1, b2) in enumerate(tb):
        now_v = float(sum((v for d, _l, v in lines if b1 <= d <= b2), Z))
        now_e = float(sum((v for d, _l, v, _p in elines if b1 <= d <= b2), Z))
        prev_v = None
        if i < len(prev_b):
            p1, p2 = prev_b[i][1], prev_b[i][2]
            prev_v = float(sum((v for d, _l, v in plines if p1 <= d <= p2), Z))
        monthly.append({'name': label, 'now': now_v, 'expenses': now_e, 'net': now_v - now_e,
                        'prev': prev_v, 'prev_name': prev_b[i][0] if i < len(prev_b) else ''})
    daily = _series(ctx, 'week', [(d, v) for d, _l, v in lines])
    daily_e = _series(ctx, 'week', [(d, v) for d, _l, v, _p in elines])
    delta = lambda now, before: (f'{(now - before) * 100 / before:+.0f}%' if before else None)

    # Latest expenses (last 8 in the window)
    latest_expenses = []
    for (d, l, v, p) in sorted(ewin, key=lambda x: x[0], reverse=True)[:8]:
        latest_expenses.append({'date': d.isoformat(), 'type': l, 'payee': p, 'amount': float(v)})
    # Latest non-fee income (Income model entries only, last 8)
    from finance.models import Income
    latest_income = []
    other_qs = (Income.objects.filter(date__range=(ctx.d1, ctx.d2))
                .select_related('income_type').order_by('-date', '-id')[:8])
    for e in other_qs:
        latest_income.append({'date': e.date.isoformat(),
                              'type': e.income_type.name if e.income_type_id else '',
                              'received_from': getattr(e, 'received_from', '') or '',
                              'amount': float(e.amount)})

    return {
        'kpis': [
            {'key': 'today', 'label': 'Income today' if a == ctx.today else f'Income on {a:%d %b}', 'value': today, 'money': True,
             'foot': f'Expenses {e_today:,.2f}', 'delta': delta(today, yday)},
            {'key': 'week', 'label': 'Income this week', 'value': week, 'money': True, 'foot': f'Expenses {e_week:,.2f}'},
            {'key': 'month', 'label': 'Income this month', 'value': month, 'money': True, 'foot': f'Expenses {e_month:,.2f}'},
            {'key': 'term', 'label': 'Income this term', 'value': term_total, 'money': True,
             'foot': f'Expenses {e_term:,.2f}' + (f' · previous {prev_total:,.2f}' if prev_total is not None else ''),
             'delta': delta(term_total, prev_total) if prev_total else None},
        ],
        'periods': [
            {'key': 'today', 'label': 'Today', 'income': today, 'expenses': e_today, 'net': today - e_today},
            {'key': 'week', 'label': 'This week', 'income': week, 'expenses': e_week, 'net': week - e_week},
            {'key': 'month', 'label': 'This month', 'income': month, 'expenses': e_month, 'net': month - e_month},
            {'key': 'term', 'label': 'This term', 'income': term_total, 'expenses': e_term, 'net': term_total - e_term},
        ],
        'types': [{'name': k, 'value': _m(v), 'share': _pct(v, win_total)} for k, v in sorted(types.items(), key=lambda kv: -kv[1])],
        'expense_types': [{'name': k, 'value': _m(v), 'share': _pct(v, ewin_total)} for k, v in sorted(etypes.items(), key=lambda kv: -kv[1])],
        'monthly': monthly,
        'prev_label': ctx.term_label(ctx.prev_term) if ctx.prev_term else '',
        'daily': daily,
        'daily_expenses': daily_e,
        'window_total': _m(win_total),
        'window_expenses_total': _m(ewin_total),
        'latest_expenses': latest_expenses,
        'latest_income': latest_income,
    }


def enquiries_section(ctx):
    from enquiries.models import Enquiry, VisitorLog, ENQUIRY_STATUS
    names = dict(ENQUIRY_STATUS)
    win = Enquiry.objects.filter(created_at__date__range=(ctx.d1, ctx.d2))
    tot = win.count()
    st = dict(win.values_list('status').annotate(n=Count('id')))
    a = ctx.anchor
    week = Enquiry.objects.filter(created_at__date__range=(a - timedelta(days=a.weekday()), a)).count()
    month = Enquiry.objects.filter(created_at__date__range=(a.replace(day=1), a)).count()
    today = Enquiry.objects.filter(created_at__date=a).count()
    enrolled = st.get('enrolled', 0)
    waiting = Enquiry.objects.filter(status='new').count()
    oldest = Enquiry.objects.filter(status='new').order_by('created_at').first()
    prev = None
    if ctx.prev_term and ctx.range == 'term':
        prev = Enquiry.objects.filter(created_at__date__range=(ctx.prev_term.start_date, ctx.prev_term.end_date)).count()
    recent = [{'name': e.student_name, 'parent': e.parent_name, 'class': e.desired_class, 'source': e.source or '—',
               'status': names.get(e.status, e.status), 'status_key': e.status,
               'date': timezone.localtime(e.created_at).strftime('%d %b %Y')}
              for e in Enquiry.objects.order_by('-created_at')[:30]]
    visitors = VisitorLog.objects.filter(arrived_at__date__range=(ctx.d1, ctx.d2)).count()
    return {
        'kpis': [
            {'key': 'total', 'label': f'Enquiries · {ctx.range_label.lower()}', 'value': tot, 'foot': f'{today} on {a:%d %b}',
             'delta': (f'{(tot - prev) * 100 / prev:+.0f}% vs last term' if prev else None)},
            {'key': 'week', 'label': 'This week', 'value': week, 'foot': f'{month} this month'},
            {'key': 'conversion', 'label': 'Conversion rate', 'value': _pct(enrolled, tot), 'suffix': '%',
             'foot': f'{enrolled} enrolled from enquiries'},
            {'key': 'waiting', 'label': 'Awaiting response', 'value': waiting,
             'foot': (f'Oldest from {timezone.localtime(oldest.created_at):%d %b}' if oldest else 'None waiting')},
            {'key': 'visitors', 'label': 'Visitors logged', 'value': visitors, 'foot': ctx.range_label},
        ],
        'funnel': [{'name': names[k], 'key': k, 'value': st.get(k, 0)} for k, _l in ENQUIRY_STATUS],
        'sources': [{'name': r['source'] or 'Not recorded', 'value': r['n']} for r in win.values('source').annotate(n=Count('id')).order_by('-n')[:8]],
        'classes': [{'name': r['desired_class'] or 'Not stated', 'value': r['n']} for r in win.values('desired_class').annotate(n=Count('id')).order_by('-n')[:10]],
        'recent': recent,
        'statuses': [{'key': k, 'name': v} for k, v in ENQUIRY_STATUS],
    }


def staff_section(ctx):
    from accounts.models import User, Role
    from hr.models import StaffProfile, LeaveRequest
    roles = dict(Role.choices)
    users = User.objects.filter(role__in=STAFF_ROLES).select_related('staff_profile__department', 'custom_role')
    if ctx.campus_id:
        users = users.filter(Q(staff_profile__campus_id=ctx.campus_id) | Q(staff_profile__campus__isnull=True))
    rows, by_role, by_dept, by_title = [], Counter(), Counter(), Counter()
    active = leave = stopped = teaching = 0
    for u in users:
        try:
            prof = u.staff_profile
        except StaffProfile.DoesNotExist:
            prof = None
        if not u.is_active or (prof and prof.status == 'exited'):
            status = 'Stopped'; stopped += 1
        elif prof and prof.status == 'leave':
            status = 'On leave'; leave += 1
        else:
            status = 'Active'; active += 1
        role = u.custom_role.name if u.custom_role_id else roles.get(u.role, u.role)
        if status != 'Stopped':
            by_role[role] += 1
            by_dept[(prof.department.name if prof and prof.department_id else 'No department')] += 1
            if prof and prof.job_title:
                by_title[prof.job_title] += 1
            teaching += u.role == 'teacher'
        rows.append({'name': u.full_name, 'role': role, 'title': prof.job_title if prof else '',
                     'department': prof.department.name if prof and prof.department_id else '',
                     'status': status, 'staff_no': prof.staff_no if prof else ''})
    working = active + leave
    joined = StaffProfile.objects.filter(date_joined__range=(ctx.d1, ctx.d2)).count()
    leaves = LeaveRequest.objects.filter(start_date__lte=ctx.d2, end_date__gte=ctx.d1)
    on_leave_today = LeaveRequest.objects.filter(status='approved', start_date__lte=ctx.anchor, end_date__gte=ctx.anchor).count()
    lt = dict(LeaveRequest._meta.get_field('leave_type').choices)
    rows.sort(key=lambda r: ({'Active': 0, 'On leave': 1, 'Stopped': 2}[r['status']], r['name']))
    return {
        'kpis': [
            {'key': 'total', 'label': 'Total staff', 'value': len(rows), 'foot': f'{joined} joined in this period'},
            {'key': 'active', 'label': 'Active staff', 'value': active, 'foot': f'{teaching} teaching · {working - teaching} non-teaching'},
            {'key': 'leave', 'label': 'On leave', 'value': leave + 0, 'foot': f'{on_leave_today} approved leave today'},
            {'key': 'stopped', 'label': 'Stopped staff', 'value': stopped, 'foot': 'Exited or account switched off'},
            {'key': 'pending', 'label': 'Leave requests pending', 'value': leaves.filter(status='pending').count(),
             'foot': f'{leaves.count()} requests in this period'},
        ],
        'status': [{'name': 'Active', 'value': active}, {'name': 'On leave', 'value': leave}, {'name': 'Stopped', 'value': stopped}],
        'roles': [{'name': k, 'value': v} for k, v in by_role.most_common()],
        'departments': [{'name': k, 'value': v} for k, v in by_dept.most_common()],
        'titles': [{'name': k, 'value': v} for k, v in by_title.most_common(12)],
        'teaching': [{'name': 'Teaching', 'value': teaching}, {'name': 'Non-teaching', 'value': working - teaching}],
        'leave_types': [{'name': lt.get(r['leave_type'], r['leave_type']), 'value': r['n']}
                        for r in leaves.values('leave_type').annotate(n=Count('id')).order_by('-n')],
        'directory': rows,
    }


def overview_section(ctx):
    u = ctx.user
    out = {'cards': []}
    st = students_section(ctx)
    out['students'] = {'total': st['kpis'][0]['value'], 'foot': st['kpis'][0]['foot'], 'by_programme': st['by_programme']}
    if _allowed(u, 'fees'):
        f = fees_section(ctx)
        out['fees'] = {'kpis': f['kpis'], 'series': f['series'], 'rate': f['collection_rate'], 'period': f['period']}
    if _allowed(u, 'income'):
        i = income_section(ctx)
        out['income'] = {'kpis': i['kpis'], 'types': i['types']}
    if _allowed(u, 'notices'):
        n = notices_section(ctx)
        out['notices'] = {'kpis': n['kpis'], 'audiences': n['audiences']}
    if _allowed(u, 'enquiries'):
        e = enquiries_section(ctx)
        out['enquiries'] = {'kpis': e['kpis'], 'sources': e['sources']}
    if _allowed(u, 'staff'):
        s = staff_section(ctx)
        out['staff'] = {'kpis': s['kpis'], 'status': s['status'], 'roles': s['roles']}
    out['student_kpis'] = st['kpis']
    return out


BUILDERS = {
    'overview': overview_section, 'settings': settings_section, 'students': students_section,
    'fees': fees_section, 'bills': bills_section, 'notices': notices_section, 'income': income_section,
    'enquiries': enquiries_section, 'staff': staff_section,
}


# ------------------------------------------------------------------ export
def _flatten(section, data):
    """The dashboard as one table: Part | Item | Value | Detail."""
    rows = []

    def kp(part, kpis):
        for k in kpis or []:
            v = k.get('value')
            if v is None:
                v = '—'
            elif k.get('money'):
                v = Decimal(str(v)).quantize(Decimal('0.01'))
            elif k.get('suffix'):
                v = f'{v}{k["suffix"]}'
            rows.append([part, k['label'], v, k.get('foot') or ''])

    def lst(part, items, value_key='value', money=False, detail=None):
        for it in items or []:
            v = it.get(value_key)
            if money and v is not None:
                v = Decimal(str(v)).quantize(Decimal('0.01'))
            rows.append([part, it.get('name', ''), v, detail(it) if detail else ''])

    if section == 'overview':
        kp('Students', data.get('student_kpis'))
        for key, label in (('fees', 'Fees'), ('income', 'Income'), ('notices', 'Notice board'),
                           ('enquiries', 'Enquiries'), ('staff', 'Staff')):
            if key in data:
                kp(label, data[key]['kpis'])
        if 'income' in data:
            lst('Income by type', data['income']['types'], money=True)
        return rows
    kp('Summary', data.get('kpis'))
    if section == 'settings':
        for g in data['checklist']:
            for it in g['items']:
                rows.append([f'Checklist · {g["group"]}', it['label'], 'Done' if it['done'] else 'Not set up', ''])
        for k, v in data['summary']:
            rows.append(['Configuration', k, v, ''])
        lst('Users by role', data['users_by_role'])
        lst('Classes by programme', data['classes_by_programme'])
    elif section == 'students':
        lst('Gender', data['gender']); lst('Enrolment by class', data['by_class'], detail=lambda i: f'capacity {i.get("capacity")}')
        lst('By programme', data['by_programme']); lst('Admissions per month', data['admissions_trend'])
        lst('Age group', data['ages']); lst('Boarding house', data['houses']); lst('Region of origin', data['regions'])
    elif section == 'fees':
        lst(f'Received per {data["period"]}', data['series'], money=True)
        for p, v in data['per'].items():
            rows.append(['Totals', f'This {p}', Decimal(str(v)).quantize(Decimal('0.01')), ''])
        lst('Payment methods', data['methods'], money=True, detail=lambda i: f'{i["count"]} payments')
        lst('Bills by status', data['invoice_status'])
        for r in data['recent']:
            rows.append(['Recent payments', f'{r["student"]} ({r["class"]})', Decimal(str(r['amount'])).quantize(Decimal('0.01')),
                         f'{r["method"]} · {r["date"]} · {r["receipt"]}'])
    elif section == 'bills':
        lst('Bill items', data['items'], money=True, detail=lambda i: f'{i["students"]} students')
        lst('By category', data['categories'], money=True)
        lst('Scholarships by type', data['scholarship_types']); lst('Recipients by programme', data['scholarship_levels'])
    elif section == 'notices':
        lst(f'Notices per {data["period"]}', data['series']); lst('By audience', data['audiences']); lst('By category', data['categories'])
        for r in data['recent']:
            rows.append(['Recent notices', r['title'], r['date'], f'{r["audience"]} · {r["category"]}'])
    elif section == 'income':
        lst('Income by type', data['types'], money=True, detail=lambda i: f'{i["share"]}%')
        for m in data['monthly']:
            rows.append(['Monthly income', m['name'], Decimal(str(m['now'])).quantize(Decimal('0.01')),
                         (f'{m["prev_name"]} previous term: {m["prev"]:,.2f}' if m['prev'] is not None else '')])
        lst('This week by day', data['daily'], money=True)
    elif section == 'enquiries':
        lst('Status', data['funnel']); lst('Source', data['sources']); lst('Class wanted', data['classes'])
        for r in data['recent']:
            rows.append(['Recent enquiries', r['name'], r['status'], f'{r["class"]} · {r["source"]} · {r["date"]}'])
    elif section == 'staff':
        lst('Status', data['status']); lst('Roles', data['roles']); lst('Departments', data['departments'])
        lst('Job titles', data['titles']); lst('Leave by type', data['leave_types'])
        for r in data['directory']:
            rows.append(['Staff list', r['name'], r['status'], ' · '.join(x for x in (r['role'], r['title'], r['department']) if x)])
    return rows


# ------------------------------------------------------------------ views
class DashboardMetaView(APIView):
    permission_classes = [CanViewAnalytics]

    def get(self, request):
        from schoolsettings.models import Term
        ctx = Ctx(request)
        terms = [{'id': t.id, 'label': f'{t.get_name_display()} {t.academic_year.name}', 'current': t.is_current,
                  'start': t.start_date, 'end': t.end_date}
                 for t in Term.objects.select_related('academic_year').order_by('-start_date')[:12]]
        return Response({
            'sections': [{'key': k, 'label': v[0], 'hint': v[1]} for k, v in SECTIONS.items() if _allowed(request.user, k)],
            'terms': terms,
            'term': ctx.term.id if ctx.term else None,
            'today': ctx.today,
        })


class DashboardSectionView(APIView):
    permission_classes = [CanViewAnalytics]

    def get(self, request, section):
        if section not in BUILDERS:
            return Response({'detail': 'No such dashboard.'}, status=404)
        if not _allowed(request.user, section):
            return Response({'detail': f'Your role cannot open the {SECTIONS[section][0]} dashboard.'}, status=403)
        ctx = Ctx(request)
        data = BUILDERS[section](ctx)
        filters = {'term': ctx.term.id if ctx.term else None, 'term_label': ctx.term_label(), 'range': ctx.range,
                   'range_label': ctx.range_label, 'from': ctx.d1, 'to': ctx.d2, 'anchor': ctx.anchor,
                   'period': ctx.period, 'generated_at': timezone.localtime()}
        fmt = request.query_params.get('file') or request.query_params.get('fmt')
        if fmt:
            from api.filexport import download, FORMATS
            if fmt not in FORMATS:
                return Response({'detail': 'Pick Excel, PDF, Word or CSV.'}, status=400)
            title = f'{SECTIONS[section][0]} dashboard'
            sub = f'{ctx.term_label()} · {ctx.range_label} ({ctx.d1:%d %b %Y} – {ctx.d2:%d %b %Y})'
            return download(fmt, f'dashboard-{section}', title, ['Part', 'Item', 'Value', 'Detail'],
                            _flatten(section, data), subtitle=sub, right_cols=[2])
        return Response({'section': section, 'filters': filters, **data})
