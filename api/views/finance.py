"""Account management: income and expense types, entries, canteen, finance reports."""
from collections import OrderedDict, defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db.models import Q, Sum
from django.db.models.functions import TruncMonth
from django.db.models.deletion import ProtectedError
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import filters, viewsets
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.filexport import download
from api.permissions import CanManageFinance, CanteenReadPermission, CanteenWritePermission
from api.serializers.finance import (
    IncomeTypeSerializer, ExpenseTypeSerializer, IncomeSerializer, ExpenseSerializer,
    CanteenCollectionSerializer,
)
from finance.ledger import check_open, fee_cash_lines, fee_cash_total
from finance.models import IncomeType, ExpenseType, Income, Expense, CanteenCollection
from schoolsettings.models import Term

Z = Decimal('0')


def _current_term():
    return Term.objects.filter(is_current=True).select_related('academic_year').first()


def _date_filter(qs, request, field='date'):
    p = request.query_params
    d1 = parse_date(p.get('date_from') or '') if p.get('date_from') else None
    d2 = parse_date(p.get('date_to') or '') if p.get('date_to') else None
    if d1:
        qs = qs.filter(**{f'{field}__gte': d1})
    if d2:
        qs = qs.filter(**{f'{field}__lte': d2})
    return qs


class _TypeViewSet(viewsets.ModelViewSet):
    permission_classes = [CanManageFinance]
    pagination_class = None

    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        if obj.entries.exists():
            return Response({'detail': f'"{obj.name}" has entries recorded against it. '
                                       'Switch it off instead of deleting it.'}, status=400)
        return super().destroy(request, *args, **kwargs)


class IncomeTypeViewSet(_TypeViewSet):
    queryset = IncomeType.objects.all()
    serializer_class = IncomeTypeSerializer


class ExpenseTypeViewSet(_TypeViewSet):
    queryset = ExpenseType.objects.all()
    serializer_class = ExpenseTypeSerializer


class _EntryViewSet(viewsets.ModelViewSet):
    permission_classes = [CanManageFinance]
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    ordering_fields = ['date', 'amount', 'created_at']
    type_field = ''
    label = ''

    def get_queryset(self):
        qs = _date_filter(super().get_queryset(), self.request)
        t = self.request.query_params.get('type')
        if t and self.type_field:
            qs = qs.filter(**{f'{self.type_field}_id': t})
        return qs

    def _open(self, *dates):
        try:
            check_open(*dates)
        except DjangoValidationError as e:
            raise DRFValidationError({'detail': e.messages[0]})

    def extra_save(self, serializer, creating):
        return {}

    def perform_create(self, serializer):
        self._open(serializer.validated_data.get('date') or timezone.localdate())
        term = serializer.validated_data.get('term') or _current_term()
        obj = serializer.save(recorded_by=self.request.user, term=term, **self.extra_save(serializer, True))
        log_audit(self.request.user, f'{self.label}.create', entity=self.label.title(), object_id=obj.id,
                  summary=f'Recorded {self.label} {obj.amount}')

    def perform_update(self, serializer):
        self._open(serializer.instance.date, serializer.validated_data.get('date'))
        obj = serializer.save(**self.extra_save(serializer, False))
        log_audit(self.request.user, f'{self.label}.update', entity=self.label.title(), object_id=obj.id,
                  summary=f'Edited {self.label} {obj.amount}')

    def perform_destroy(self, instance):
        self._open(instance.date)
        log_audit(self.request.user, f'{self.label}.delete', entity=self.label.title(), object_id=instance.id,
                  summary=f'Deleted {self.label} {instance.amount}')
        instance.delete()


class IncomeViewSet(_EntryViewSet):
    queryset = Income.objects.select_related('income_type', 'recorded_by').all()
    serializer_class = IncomeSerializer
    search_fields = ['received_from', 'reference', 'description', 'income_type__name']
    type_field = 'income_type'
    label = 'income'


class ExpenseViewSet(_EntryViewSet):
    # all_objects: the list shows requests waiting for approval and rejected ones too
    queryset = Expense.all_objects.select_related('expense_type', 'recorded_by', 'supplier', 'account',
                                                  'approved_by').all()
    serializer_class = ExpenseSerializer
    search_fields = ['paid_to', 'reference', 'description', 'expense_type__name', 'supplier__name']
    type_field = 'expense_type'
    label = 'expense'

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('supplier'):
            qs = qs.filter(supplier_id=p['supplier'])
        return qs

    # Changing any of these on an approved expense is a new spending decision.
    MATERIAL = ('amount', 'paid_to', 'supplier', 'account', 'expense_type', 'method', 'date')

    def _needs_approval(self, amount, data, instance=None):
        """Above the threshold, or several same-day payments to one payee that add up to it."""
        from finance.models import FinanceSettings
        limit = FinanceSettings.get().approval_threshold
        if not (limit and limit > 0) or amount is None:
            return False
        if amount >= limit:
            return True
        # Splitting one bill into several just-under-the-limit expenses ("structuring")
        day = data.get('date', getattr(instance, 'date', None)) or timezone.localdate()
        payee = (data.get('paid_to', getattr(instance, 'paid_to', '')) or '').strip()
        supplier = data.get('supplier', getattr(instance, 'supplier', None))
        if not payee and not supplier:
            return False
        same = Expense.all_objects.filter(date=day).exclude(status='rejected')
        same = same.filter(supplier=supplier) if supplier else same.filter(paid_to__iexact=payee)
        if instance is not None:
            same = same.exclude(pk=instance.pk)
        total = sum((e.amount for e in same), amount)
        return total >= limit

    def extra_save(self, serializer, creating):
        """Separation of duties for spending.

        * Above the approval threshold (or when same-day payments to one payee add
          up to it) an expense waits for approval, whoever records it — the head's
          and administrators' own expenses included.
        * Nobody approves an expense they recorded (see ExpenseDecisionView).
        * Changing the amount, payee, supplier, account, type, method or date of an
          approved expense above the threshold sends it back for approval.
        """
        data = serializer.validated_data
        inst = serializer.instance
        amount = data.get('amount', getattr(inst, 'amount', None))
        needs = self._needs_approval(amount, data, inst)
        if creating:
            return {'status': 'pending'} if needs else {'status': 'approved'}
        changed = [f for f in self.MATERIAL if f in data and data[f] != getattr(inst, f)]
        if inst.status == 'rejected' or (changed and (needs or inst.status == 'pending')):
            return {'status': 'pending' if needs else 'approved', 'approved_by': None, 'approved_at': None}
        return {}

    def perform_destroy(self, instance):
        from rest_framework.exceptions import PermissionDenied
        user = self.request.user
        if instance.status == 'approved' and not getattr(user, 'is_school_admin', False):
            raise PermissionDenied('Approved expenses can only be deleted by the head or an administrator.')
        if instance.status == 'pending' and instance.recorded_by_id != user.id \
                and not getattr(user, 'is_school_admin', False):
            raise PermissionDenied('Only the person who recorded this request, or the head, can withdraw it.')
        super().perform_destroy(instance)


class CanteenViewSet(_EntryViewSet):
    permission_classes = [CanteenWritePermission]
    queryset = CanteenCollection.objects.select_related('school_class', 'student', 'recorded_by').all()
    serializer_class = CanteenCollectionSerializer
    search_fields = ['notes', 'school_class__name', 'student__full_name']
    label = 'canteen'

    def get_queryset(self):
        qs = super().get_queryset()
        c = self.request.query_params.get('class')
        if c:
            qs = qs.filter(school_class_id=c)
        return qs


# ---------------------------------------------------------------------------
# Totals
# ---------------------------------------------------------------------------
def _sum(qs, field='amount'):
    return qs.aggregate(s=Sum(field))['s'] or Z


def _fees(d1=None, d2=None, term=None):
    """Fee money received (cash basis): see finance.ledger."""
    if term is not None:
        d1 = max(d1, term.start_date) if d1 else term.start_date
        d2 = min(d2, term.end_date) if d2 else term.end_date
    return fee_cash_total(d1, d2)


def _window(model, d1=None, d2=None, term=None):
    qs = model.objects.all()
    if term is not None:
        qs = qs.filter(Q(term=term) | Q(term__isnull=True, date__gte=term.start_date, date__lte=term.end_date))
    if d1:
        qs = qs.filter(date__gte=d1)
    if d2:
        qs = qs.filter(date__lte=d2)
    return qs


def period_totals(d1=None, d2=None, term=None):
    fees = _fees(d1, d2, term)
    other = _sum(_window(Income, d1, d2, term))
    canteen = _sum(_window(CanteenCollection, d1, d2, term))
    spent = _sum(_window(Expense, d1, d2, term))
    income = fees + other + canteen
    return {'fees': fees, 'other_income': other, 'canteen': canteen, 'income': income,
            'expenses': spent, 'net': income - spent}


def periods():
    today = timezone.localdate()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    term = _current_term()
    out = OrderedDict()
    out['today'] = ('Today', period_totals(today, today))
    out['week'] = ('This week', period_totals(week_start, today))
    out['month'] = ('This month', period_totals(month_start, today))
    if term:
        out['term'] = (f'{term.get_name_display()} {term.academic_year.name}', period_totals(term=term))
    out['overall'] = ('Overall', period_totals())
    return out


class FinanceSummaryView(APIView):
    """Dashboard figures: today, this week, this month, this term, overall."""
    permission_classes = [CanManageFinance]

    def get(self, request):
        today = timezone.localdate()
        month_start = today.replace(day=1)
        term = _current_term()
        cards = [{'key': k, 'label': lbl, **v} for k, (lbl, v) in periods().items()]

        def by_type(model, type_field, d1=None, term=None):
            qs = _window(model, d1, None, term)
            return [{'name': r[f'{type_field}__name'] or '—', 'total': r['t']}
                    for r in qs.values(f'{type_field}__name').annotate(t=Sum('amount')).order_by('-t')]

        start = (month_start - timedelta(days=330)).replace(day=1)
        series = defaultdict(lambda: {'income': Z, 'expenses': Z})
        for d, _label, amt, _m in fee_cash_lines(start):
            series[d.strftime('%Y-%m')]['income'] += amt
        for model, key in ((Income, 'income'), (CanteenCollection, 'income'), (Expense, 'expenses')):
            for r in (model.objects.filter(date__gte=start).annotate(m=TruncMonth('date'))
                      .values('m').annotate(t=Sum('amount'))):
                series[r['m'].strftime('%Y-%m')][key] += r['t'] or Z
        months = []
        cur = start
        while cur <= today:
            k = cur.strftime('%Y-%m')
            months.append({'month': cur.strftime('%b %Y'), **series[k]})
            cur = (cur.replace(day=28) + timedelta(days=4)).replace(day=1)

        return Response({
            'term': f'{term.get_name_display()} · {term.academic_year.name}' if term else None,
            'periods': cards,
            'expenses_by_type_month': by_type(Expense, 'expense_type', month_start),
            'expenses_by_type_term': by_type(Expense, 'expense_type', term=term) if term else [],
            'income_by_type_term': by_type(Income, 'income_type', term=term) if term else by_type(Income, 'income_type'),
            'monthly': months,
            'recent_expenses': ExpenseSerializer(Expense.objects.select_related('expense_type')[:6], many=True).data,
            'recent_income': IncomeSerializer(Income.objects.select_related('income_type')[:6], many=True).data,
        })


def _bucket(d, group):
    if group == 'day':
        return d.isoformat(), d.strftime('%a %d %b %Y')
    if group == 'week':
        ws = d - timedelta(days=d.weekday())
        return ws.isoformat(), f'Week of {ws:%d %b %Y}'
    if group == 'month':
        return d.strftime('%Y-%m'), d.strftime('%B %Y')
    return 'all', 'Overall'


class FinanceReportView(APIView):
    """Income or expense report grouped by day, week, month or overall.

    GET ?kind=income|expense&group=day|week|month|overall&date_from=&date_to=
        &file=csv|xlsx|pdf (optional: download instead of JSON)
    Income includes fee payments and canteen collections as their own lines.
    """
    permission_classes = [CanManageFinance]

    def get(self, request):
        p = request.query_params
        kind = {'expenses': 'expense'}.get(p.get('kind', 'income'), p.get('kind', 'income'))
        group = p.get('group', 'month')
        if kind not in ('income', 'expense') or group not in ('day', 'week', 'month', 'overall'):
            return Response({'detail': 'Unknown report.'}, status=400)
        d1 = parse_date(p.get('date_from') or '') if p.get('date_from') else None
        d2 = parse_date(p.get('date_to') or '') if p.get('date_to') else None

        entries = []   # (date, type, amount)
        if kind == 'expense':
            for e in _window(Expense, d1, d2).select_related('expense_type'):
                entries.append((e.date, e.expense_type.name, e.amount))
        else:
            for e in _window(Income, d1, d2).select_related('income_type'):
                entries.append((e.date, e.income_type.name, e.amount))
            for c in _window(CanteenCollection, d1, d2):
                entries.append((c.date, 'Canteen', c.amount))
            for d, label, amt, _m in fee_cash_lines(d1, d2):
                entries.append((d, label, amt))

        groups = OrderedDict()
        types = set()
        for d, t, amt in sorted(entries, key=lambda x: x[0], reverse=True):
            key, label = _bucket(d, group)
            g = groups.setdefault(key, {'key': key, 'label': label, 'by_type': defaultdict(lambda: Z), 'total': Z, 'count': 0})
            g['by_type'][t] += amt
            g['total'] += amt
            g['count'] += 1
            types.add(t)
        types = sorted(types)
        total = sum((g['total'] for g in groups.values()), Z)
        rows = [{'key': g['key'], 'label': g['label'], 'count': g['count'], 'total': g['total'],
                 'by_type': {t: g['by_type'].get(t, Z) for t in types}} for g in groups.values()]

        fmt = p.get('file')
        if fmt:
            headers = ['Period'] + types + ['Total']
            table = [[r['label']] + [r['by_type'][t] for t in types] + [r['total']] for r in rows]
            totals = ['Total'] + [sum((r['by_type'][t] for r in rows), Z) for t in types] + [total]
            span = ' to '.join(x for x in [d1 and d1.isoformat(), d2 and d2.isoformat()] if x) or 'All dates'
            title = f'{"Income" if kind == "income" else "Expense"} report — by {group}'
            return download(fmt, f'{kind}-report', title, headers, table, subtitle=span, totals=totals,
                            right_cols=list(range(1, len(headers))))
        return Response({'kind': kind, 'group': group, 'types': types, 'rows': rows, 'total': total})


class FinanceEntriesExportView(APIView):
    """Download the raw income, expense or canteen entries for a date range."""
    permission_classes = [CanManageFinance]

    def get(self, request, kind):
        fmt = request.query_params.get('file', 'xlsx')
        if kind == 'income':
            qs = _date_filter(Income.objects.select_related('income_type', 'recorded_by'), request)
            headers = ['Date', 'Type', 'Received from', 'Method', 'Reference', 'Description', 'Recorded by', 'Amount']
            rows = [[e.date.isoformat(), e.income_type.name, e.received_from, e.get_method_display(),
                     e.reference, e.description, e.recorded_by.full_name if e.recorded_by else '', e.amount] for e in qs]
            title = 'Income entries'
        elif kind == 'expense':
            qs = _date_filter(Expense.objects.select_related('expense_type', 'recorded_by'), request)
            headers = ['Date', 'Type', 'Paid to', 'Method', 'Reference', 'Description', 'Recorded by', 'Amount']
            rows = [[e.date.isoformat(), e.expense_type.name, e.paid_to, e.get_method_display(),
                     e.reference, e.description, e.recorded_by.full_name if e.recorded_by else '', e.amount] for e in qs]
            title = 'Expense entries'
        elif kind == 'canteen':
            qs = _date_filter(CanteenCollection.objects.select_related('school_class', 'student', 'recorded_by'), request)
            headers = ['Date', 'Class', 'Student', 'Pupils paid', 'Method', 'Notes', 'Recorded by', 'Amount']
            rows = [[c.date.isoformat(), c.school_class.name if c.school_class else '',
                     c.student.full_name if c.student else '', c.pupils, c.get_method_display(), c.notes,
                     c.recorded_by.full_name if c.recorded_by else '', c.amount] for c in qs]
            title = 'Canteen collections'
        else:
            return Response({'detail': 'Unknown export.'}, status=404)
        total = sum((r[-1] for r in rows), Z)
        totals = ['Total'] + [''] * (len(headers) - 2) + [total]
        p = request.query_params
        span = ' to '.join(x for x in [p.get('date_from'), p.get('date_to')] if x) or 'All dates'
        return download(fmt, kind, title, headers, rows, subtitle=span, totals=totals, right_cols=[len(headers) - 1])


class CanteenReportView(APIView):
    """Canteen collections per day and per class for a date range."""
    permission_classes = [CanteenReadPermission]

    def get(self, request):
        today = timezone.localdate()
        qs = _date_filter(CanteenCollection.objects.select_related('school_class'), request)
        if not request.query_params.get('date_from') and not request.query_params.get('date_to'):
            qs = qs.filter(date__gte=today - timedelta(days=30))
        by_day = [{'date': r['date'], 'total': r['t'], 'pupils': r['n']}
                  for r in qs.values('date').annotate(t=Sum('amount'), n=Sum('pupils')).order_by('-date')]
        by_class = [{'class_name': r['school_class__name'] or 'Not set', 'total': r['t'], 'pupils': r['n']}
                    for r in qs.values('school_class__name').annotate(t=Sum('amount'), n=Sum('pupils')).order_by('-t')]
        fmt = request.query_params.get('file')
        if fmt:
            rows = [[d['date'].isoformat(), d['pupils'] or 0, d['total']] for d in by_day]
            totals = ['Total', sum(r[1] for r in rows), sum((r[2] for r in rows), Z)]
            return download(fmt, 'canteen-report', 'Canteen collections by day', ['Date', 'Pupils paid', 'Amount'],
                            rows, totals=totals, right_cols=[1, 2])
        return Response({
            'today': _sum(CanteenCollection.objects.filter(date=today)),
            'week': _sum(CanteenCollection.objects.filter(date__gte=today - timedelta(days=today.weekday()))),
            'month': _sum(CanteenCollection.objects.filter(date__gte=today.replace(day=1))),
            'total': _sum(qs), 'by_day': by_day, 'by_class': by_class,
        })
