"""Double-entry books, fixed-asset register and sibling discounts.

  /finance/gl/accounts/                 chart of accounts (CRUD); <id>/ledger/ for the account's ledger
  /finance/gl/journals/                 journals (list, manual journal create/delete); <id>/reverse/
  /finance/gl/trial-balance/            ?date_to (&file=)
  /finance/gl/balance-sheet/            ?date_to (&file=)
  /finance/gl/profit-loss/              ?date_from&date_to | ?term (&file=)
  /finance/gl/rebuild/                  POST: re-post every automatic journal
  /finance/asset-categories/            CRUD
  /finance/assets/                      register CRUD, <id>/dispose/, <id>/reinstate/, ?file= export
  /finance/depreciation/                GET preview + runs, POST run a month, DELETE <id>/ undo latest run
  /billing/sibling-rules/               CRUD
  /billing/siblings/                    GET families (+ ?term preview), POST {term} re-apply to that term's bills
  /billing/siblings/link/               POST {student, family_code, exclude, note}
"""
from datetime import date
from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.filexport import download
from api.permissions import CanManageFinance, CanSeeFees
from api.views.finance_extra import _dates, _open
from billing.models import FamilyLink, Invoice, SiblingDiscountRule, apply_discounts_to_invoice
from billing.siblings import FamilyIndex, discount_base, rule_for
from finance import assets as fa
from finance import gl
from finance.models import (
    AssetCategory, Depreciation, DepreciationRun, FinanceAccount, FixedAsset, GLAccount, JournalEntry, JournalLine,
)
from schoolsettings.models import Term
from students.models import Student

Z = Decimal('0')


def _money(v):
    return f'{Decimal(v or 0):,.2f}'


def _fmt(request):
    return request.query_params.get('file')


def _is_admin(request):
    return bool(getattr(request.user, 'is_school_admin', False))


class AdminWriteFees(CanSeeFees):
    message = 'Only the head or an administrator can change this.'

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or _is_admin(request)


# =====================================================================
# Chart of accounts
# =====================================================================
class GLAccountSerializer(serializers.ModelSerializer):
    type_display = serializers.CharField(source='get_type_display', read_only=True)
    is_system = serializers.SerializerMethodField()
    balance = serializers.SerializerMethodField()

    class Meta:
        model = GLAccount
        fields = ('id', 'code', 'name', 'type', 'type_display', 'description', 'is_active', 'is_system', 'balance')

    def get_is_system(self, o):
        return bool(o.system_key)

    def get_balance(self, o):
        sums = self.context.get('sums') or {}
        dr, cr = sums.get(o.id, (Z, Z))
        return str(dr - cr if o.debit_normal else cr - dr)

    def validate_code(self, v):
        v = (v or '').strip()
        if not v:
            raise serializers.ValidationError('Give the account a code, e.g. 5150.')
        return v

    def validate(self, attrs):
        inst = self.instance
        if inst and inst.system_key and 'type' in attrs and attrs['type'] != inst.type:
            raise serializers.ValidationError({'type': 'The type of a system account cannot change.'})
        if inst and 'type' in attrs and attrs['type'] != inst.type and inst.lines.exists():
            raise serializers.ValidationError({'type': 'This account already has postings; its type cannot change.'})
        return attrs


class GLAccountViewSet(viewsets.ModelViewSet):
    queryset = GLAccount.objects.all()
    serializer_class = GLAccountSerializer
    permission_classes = [CanManageFinance]
    pagination_class = None

    def get_queryset(self):
        gl.ensure_built()
        gl.ensure_chart()
        qs = GLAccount.objects.all()
        t = self.request.query_params.get('type')
        if t:
            qs = qs.filter(type=t)
        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.request.method == 'GET':
            ctx['sums'] = gl._sums(None, parse_date(self.request.query_params.get('date_to') or '') or None)
        return ctx

    def perform_create(self, serializer):
        a = serializer.save()
        log_audit(self.request.user, 'gl.account', f'Added ledger account {a}', entity='GLAccount', object_id=a.id)

    def destroy(self, request, *args, **kwargs):
        a = self.get_object()
        if a.system_key:
            return Response({'detail': 'This account is used by the system and cannot be deleted. '
                                       'You can rename it.'}, status=400)
        if a.lines.exists():
            return Response({'detail': 'This account has postings. Make it inactive instead.'}, status=400)
        log_audit(request.user, 'gl.account', f'Deleted ledger account {a}', entity='GLAccount', object_id=a.id)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['get'])
    def ledger(self, request, pk=None):
        acct = self.get_object()
        d1, d2 = _dates(request)
        data = gl.account_ledger(acct, d1, d2)
        if _fmt(request):
            rows = [[l['date'], l['number'], l['memo'], l['description'], l['student'],
                     _money(l['debit']), _money(l['credit']), _money(l['balance'])] for l in data['lines']]
            return download(_fmt(request), f'ledger-{acct.code}', f'Ledger: {acct.code} {acct.name}',
                            ['Date', 'Journal', 'Details', 'Line', 'Student', 'Debit', 'Credit', 'Balance'], rows,
                            subtitle=f'Opening balance {_money(data["opening"])}',
                            totals=['', '', 'Totals', '', '', _money(data['total_debit']),
                                    _money(data['total_credit']), _money(data['closing'])], right_cols=[5, 6, 7])
        return Response({'account': GLAccountSerializer(acct).data, **data})


# =====================================================================
# Journals
# =====================================================================
def _entry_json(e):
    lines = list(e.lines.all())
    return {'id': e.id, 'number': e.number, 'date': e.date, 'memo': e.memo, 'reference': e.reference,
            'source': e.source, 'source_id': e.source_id, 'kind': e.kind, 'is_manual': e.is_manual,
            'reversal_of': e.reversal_of_id, 'reversed': bool(getattr(e, 'n_rev', 0)),
            'created_by': e.created_by.full_name if e.created_by_id else '',
            'total': str(sum((l.debit for l in lines), Z)),
            'lines': [{'id': l.id, 'account': l.account_id, 'code': l.account.code, 'account_name': l.account.name,
                       'debit': str(l.debit), 'credit': str(l.credit), 'description': l.description,
                       'student': l.student.full_name if l.student_id else ''} for l in lines]}


def _dec(v, label):
    try:
        d = Decimal(str(v or 0)).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        raise serializers.ValidationError({'detail': f'{label} is not a number.'})
    if d < 0:
        raise serializers.ValidationError({'detail': f'{label} cannot be negative.'})
    return d


CONTROLLED_KEYS = ('cash_unassigned', 'fees_receivable', 'student_credit')


def _controlled(acct):
    """Cash, bank and MoMo accounts, fees receivable and student credit. These are kept
    in step with real records (payments, expenses, transfers), so a bursar cannot move
    them with a hand-made journal: that would hide a shortage without a second person."""
    key = acct.system_key or ''
    return key in CONTROLLED_KEYS or key.startswith('finance_account:') or \
        FinanceAccount.objects.filter(gl_account=acct).exists()


class JournalViewSet(viewsets.ViewSet):
    permission_classes = [CanManageFinance]

    def list(self, request):
        gl.ensure_built()
        p = request.query_params
        d1, d2 = _dates(request)
        qs = (JournalEntry.objects.select_related('created_by')
              .prefetch_related('lines__account', 'lines__student').annotate(n_rev=Count('reversals')))
        if d1:
            qs = qs.filter(date__gte=d1)
        if d2:
            qs = qs.filter(date__lte=d2)
        if p.get('source'):
            qs = qs.filter(source=p['source'])
        if p.get('account'):
            qs = qs.filter(lines__account_id=p['account']).distinct()
        if p.get('q'):
            q = p['q'].strip()
            qs = qs.filter(Q(memo__icontains=q) | Q(number__icontains=q) | Q(reference__icontains=q))
        total = qs.count()
        try:
            limit = max(1, min(int(p.get('limit') or 200), 1000))
        except ValueError:
            limit = 200
        return Response({'count': total, 'results': [_entry_json(e) for e in qs[:limit]]})

    def retrieve(self, request, pk=None):
        e = JournalEntry.objects.filter(pk=pk).prefetch_related('lines__account', 'lines__student').first()
        if not e:
            return Response({'detail': 'Journal not found.'}, status=404)
        return Response(_entry_json(e))

    @transaction.atomic
    def create(self, request):
        gl.ensure_built()
        data = request.data
        day = parse_date(str(data.get('date') or '')) or timezone.localdate()
        memo = (data.get('memo') or '').strip()
        if not memo:
            return Response({'detail': 'Say what this journal is for.'}, status=400)
        _open(day)
        raw = data.get('lines') or []
        lines = []
        for i, l in enumerate(raw, 1):
            acct = GLAccount.objects.filter(pk=l.get('account')).first()
            if not acct:
                if not (l.get('debit') or l.get('credit')):
                    continue
                return Response({'detail': f'Line {i}: choose an account.'}, status=400)
            dr = _dec(l.get('debit'), f'Line {i} debit'); cr = _dec(l.get('credit'), f'Line {i} credit')
            if dr and cr:
                return Response({'detail': f'Line {i}: put the amount in either debit or credit, not both.'}, status=400)
            if not dr and not cr:
                continue
            if not acct.is_active:
                return Response({'detail': f'Line {i}: {acct} is inactive.'}, status=400)
            lines.append(JournalLine(account=acct, debit=dr, credit=cr, description=(l.get('description') or '')[:240]))
        if len(lines) < 2:
            return Response({'detail': 'A journal needs at least two lines.'}, status=400)
        if not _is_admin(request):
            guarded = [l.account for l in lines if _controlled(l.account)]
            if guarded:
                return Response({'detail': f'{guarded[0]} holds real money or what families owe. Record a payment, '
                                           'expense, income or transfer instead, or ask the head or an administrator '
                                           'to post this journal.'}, status=403)
        tdr = sum((l.debit for l in lines), Z); tcr = sum((l.credit for l in lines), Z)
        if tdr != tcr:
            return Response({'detail': f'Debits ({_money(tdr)}) and credits ({_money(tcr)}) must be equal.'},
                            status=400)
        e = JournalEntry.objects.create(date=day, memo=memo[:240], reference=(data.get('reference') or '')[:80],
                                        source='manual', created_by=request.user)
        e.number = f'JV-{e.id:06d}'
        e.save(update_fields=['number'])
        for l in lines:
            l.entry = e
        JournalLine.objects.bulk_create(lines)
        log_audit(request.user, 'gl.journal', f'Manual journal {e.number}: {memo} ({_money(tdr)})',
                  entity='JournalEntry', object_id=e.id)
        return Response(_entry_json(e), status=201)

    def destroy(self, request, pk=None):
        e = JournalEntry.objects.filter(pk=pk).first()
        if not e:
            return Response({'detail': 'Journal not found.'}, status=404)
        if not e.is_manual:
            return Response({'detail': 'This journal was made from a record (bill, payment, expense...). '
                                       'Change or delete that record instead.'}, status=400)
        if not _is_admin(request):
            return Response({'detail': 'Posted journals are corrected with "Reverse", which keeps both entries. '
                                       'Only the head or an administrator can delete one.'}, status=403)
        _open(e.date)
        log_audit(request.user, 'gl.journal', f'Deleted manual journal {e.number}: {e.memo}',
                  entity='JournalEntry', object_id=e.id)
        e.delete()
        return Response(status=204)

    @action(detail=True, methods=['post'])
    @transaction.atomic
    def reverse(self, request, pk=None):
        e = JournalEntry.objects.filter(pk=pk).prefetch_related('lines').first()
        if not e:
            return Response({'detail': 'Journal not found.'}, status=404)
        if not e.is_manual:
            return Response({'detail': 'Only manual journals can be reversed here.'}, status=400)
        if e.reversals.exists():
            return Response({'detail': 'This journal has already been reversed.'}, status=400)
        if not _is_admin(request) and any(_controlled(l.account) for l in e.lines.all()):
            return Response({'detail': 'This journal moves real money or what families owe. Ask the head or an '
                                       'administrator to reverse it.'}, status=403)
        day = parse_date(str(request.data.get('date') or '')) or timezone.localdate()
        _open(day)
        r = JournalEntry.objects.create(date=day, memo=f'Reversal of {e.number}: {e.memo}'[:240], source='manual',
                                        reference=e.reference, reversal_of=e, created_by=request.user)
        r.number = f'JV-{r.id:06d}'
        r.save(update_fields=['number'])
        JournalLine.objects.bulk_create([JournalLine(entry=r, account_id=l.account_id, debit=l.credit, credit=l.debit,
                                                     description=l.description) for l in e.lines.all()])
        log_audit(request.user, 'gl.journal', f'Reversed {e.number} with {r.number}', entity='JournalEntry',
                  object_id=r.id)
        return Response(_entry_json(r), status=201)


# =====================================================================
# Statements
# =====================================================================
def _as_of(request):
    return parse_date(request.query_params.get('date_to') or '') or None


class TrialBalanceView(APIView):
    permission_classes = [CanManageFinance]

    def get(self, request):
        gl.ensure_built()
        d2 = _as_of(request)
        tb = gl.trial_balance(d2)
        if _fmt(request):
            rows = [[r['code'], r['name'], r['type'].title(), _money(r['debit']) if r['debit'] else '',
                     _money(r['credit']) if r['credit'] else ''] for r in tb['rows']]
            return download(_fmt(request), 'trial-balance', 'Trial balance',
                            ['Code', 'Account', 'Type', 'Debit', 'Credit'], rows,
                            subtitle=f'As at {(d2 or timezone.localdate()):%d %b %Y}',
                            totals=['', 'Totals', '', _money(tb['total_debit']), _money(tb['total_credit'])],
                            right_cols=[3, 4])
        return Response({**tb, 'as_at': d2 or timezone.localdate(), 'checks': gl.check_against_records(),
                         'built_at': gl_built_at()})


def gl_built_at():
    from finance.models import FinanceSettings
    return FinanceSettings.get().gl_built_at


class BalanceSheetView(APIView):
    permission_classes = [CanManageFinance]

    def get(self, request):
        gl.ensure_built()
        d2 = _as_of(request)
        bs = gl.balance_sheet(d2)
        if _fmt(request):
            rows = [['ASSETS', '', '']]
            rows += [[r['code'], r['name'], _money(r['amount'])] for r in bs['assets']]
            rows += [['', 'Total assets', _money(bs['total_assets'])], ['LIABILITIES', '', '']]
            rows += [[r['code'], r['name'], _money(r['amount'])] for r in bs['liabilities']]
            rows += [['', 'Total liabilities', _money(bs['total_liabilities'])], ['EQUITY / FUND', '', '']]
            rows += [[r['code'], r['name'], _money(r['amount'])] for r in bs['equity']]
            rows += [['', 'Surplus / (deficit) to date', _money(bs['surplus'])],
                     ['', 'Total equity', _money(bs['total_equity'])]]
            return download(_fmt(request), 'balance-sheet', 'Balance sheet (statement of financial position)',
                            ['Code', 'Account', 'Amount'], rows,
                            subtitle=f'As at {(d2 or timezone.localdate()):%d %b %Y}',
                            totals=['', 'Liabilities + equity', _money(bs['total_liabilities'] + bs['total_equity'])],
                            right_cols=[2])
        return Response({**bs, 'as_at': d2 or timezone.localdate()})


class ProfitLossView(APIView):
    permission_classes = [CanManageFinance]

    def get(self, request):
        gl.ensure_built()
        d1, d2 = _dates(request)
        pl = gl.profit_and_loss(d1, d2)
        if _fmt(request):
            rows = [['INCOME', '', '']] + [[r['code'], r['name'], _money(r['amount'])] for r in pl['income']]
            rows += [['', 'Total income', _money(pl['total_income'])], ['EXPENDITURE', '', '']]
            rows += [[r['code'], r['name'], _money(r['amount'])] for r in pl['expenses']]
            rows += [['', 'Total expenditure', _money(pl['total_expenses'])]]
            span = f'{d1:%d %b %Y} to {d2:%d %b %Y}' if d1 and d2 else 'All dates'
            return download(_fmt(request), 'income-expenditure-accrual', 'Income & expenditure (accrual, from the ledger)',
                            ['Code', 'Account', 'Amount'], rows, subtitle=span,
                            totals=['', 'Surplus / (deficit)', _money(pl['surplus'])], right_cols=[2])
        return Response({**pl, 'date_from': d1, 'date_to': d2})


class GLRebuildView(APIView):
    permission_classes = [CanManageFinance]

    def post(self, request):
        gl.rebuild()
        log_audit(request.user, 'gl.rebuild', 'Re-posted the ledger from the records', entity='JournalEntry')
        tb = gl.trial_balance()
        return Response({'ok': True, 'balanced': tb['balanced'], 'journals': JournalEntry.objects.count(),
                         'built_at': gl_built_at()})


# =====================================================================
# Fixed assets
# =====================================================================
class AssetCategorySerializer(serializers.ModelSerializer):
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    assets = serializers.IntegerField(source='assets.count', read_only=True)

    class Meta:
        model = AssetCategory
        fields = ('id', 'name', 'method', 'method_display', 'useful_life_years', 'rate_percent', 'notes', 'assets')

    def validate(self, attrs):
        life = attrs.get('useful_life_years', getattr(self.instance, 'useful_life_years', 5))
        rate = attrs.get('rate_percent', getattr(self.instance, 'rate_percent', 20))
        if life is not None and life <= 0:
            raise serializers.ValidationError({'useful_life_years': 'Useful life must be more than zero.'})
        if rate is not None and not (0 < rate <= 100):
            raise serializers.ValidationError({'rate_percent': 'Rate must be between 0 and 100.'})
        return attrs


class AssetCategoryViewSet(viewsets.ModelViewSet):
    queryset = AssetCategory.objects.all()
    serializer_class = AssetCategorySerializer
    permission_classes = [CanManageFinance]
    pagination_class = None

    def destroy(self, request, *args, **kwargs):
        if self.get_object().assets.exists():
            return Response({'detail': 'This category has assets. Move them first.'}, status=400)
        return super().destroy(request, *args, **kwargs)


FINANCIAL_FIELDS = ('cost', 'purchase_date', 'residual_value', 'method', 'useful_life_years', 'rate_percent',
                    'funding', 'paid_from', 'method_paid', 'opening_depreciation', 'category')


class FixedAssetSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    supplier_name = serializers.CharField(source='supplier.name', read_only=True, default='')
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    funding_display = serializers.CharField(source='get_funding_display', read_only=True)
    paid_from_name = serializers.CharField(source='paid_from.name', read_only=True, default='')
    dep_method = serializers.CharField(read_only=True)
    accumulated = serializers.SerializerMethodField()
    book_value = serializers.SerializerMethodField()
    months_charged = serializers.SerializerMethodField()

    class Meta:
        model = FixedAsset
        fields = ('id', 'tag', 'name', 'category', 'category_name', 'description', 'serial_no', 'location',
                  'custodian', 'supplier', 'supplier_name', 'purchase_date', 'cost', 'residual_value', 'method',
                  'dep_method', 'useful_life_years', 'rate_percent', 'funding', 'funding_display', 'paid_from',
                  'paid_from_name', 'method_paid', 'opening_depreciation', 'status', 'status_display',
                  'disposal_date', 'disposal_proceeds', 'disposal_account', 'disposal_note', 'accumulated',
                  'book_value', 'months_charged', 'created_at')
        read_only_fields = ('tag', 'status', 'disposal_date', 'disposal_proceeds', 'disposal_account',
                            'disposal_note', 'created_at')

    def get_accumulated(self, o):
        return str(fa.accumulated(o))

    def get_book_value(self, o):
        return str(Z if o.status != 'active' else fa.book_value(o))

    def get_months_charged(self, o):
        return o.depreciations.count()

    def validate(self, attrs):
        g = lambda k, d=None: attrs.get(k, getattr(self.instance, k, d) if self.instance else d)  # noqa: E731
        cost = g('cost') or Z
        if cost <= 0:
            raise serializers.ValidationError({'cost': 'Cost must be more than zero.'})
        if (g('residual_value') or Z) < 0 or (g('residual_value') or Z) >= cost:
            raise serializers.ValidationError({'residual_value': 'Residual value must be at least 0 and less than the cost.'})
        if (g('opening_depreciation') or Z) < 0 or (g('opening_depreciation') or Z) > cost - (g('residual_value') or Z):
            raise serializers.ValidationError({'opening_depreciation': 'Depreciation already built up must be between 0 and cost less residual value.'})
        if g('funding') != 'existing' and g('opening_depreciation'):
            raise serializers.ValidationError({'opening_depreciation': 'Only already-owned assets can come with depreciation.'})
        if g('funding') == 'payable' and not g('supplier'):
            raise serializers.ValidationError({'supplier': 'Choose the supplier the school owes.'})
        if self.instance and self.instance.depreciations.exists():
            changed = [f for f in FINANCIAL_FIELDS if f in attrs and attrs[f] != getattr(self.instance, f)]
            if changed:
                raise serializers.ValidationError({'detail': 'Depreciation has been charged on this asset, so its cost, '
                                                             'dates and method cannot change. Undo the depreciation runs first.'})
        return attrs


class FixedAssetViewSet(viewsets.ModelViewSet):
    queryset = FixedAsset.objects.select_related('category', 'supplier', 'paid_from').all()
    serializer_class = FixedAssetSerializer
    permission_classes = [CanManageFinance]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('status'):
            qs = qs.filter(status=p['status'])
        if p.get('category'):
            qs = qs.filter(category_id=p['category'])
        if p.get('q'):
            q = p['q'].strip()
            qs = qs.filter(Q(name__icontains=q) | Q(tag__icontains=q) | Q(location__icontains=q)
                           | Q(serial_no__icontains=q) | Q(custodian__icontains=q))
        return qs

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        if _fmt(request):
            rows, tc, ta, tb = [], Z, Z, Z
            for a in qs:
                acc = fa.accumulated(a); bv = Z if a.status != 'active' else a.cost - acc
                tc += a.cost; ta += acc; tb += bv
                rows.append([a.tag, a.name, a.category.name, a.location, a.custodian, a.purchase_date,
                             _money(a.cost), _money(acc), _money(bv), a.get_status_display()])
            return download(_fmt(request), 'asset-register', 'Fixed-asset register',
                            ['Tag', 'Asset', 'Category', 'Location', 'Custodian', 'Bought', 'Cost',
                             'Acc. depreciation', 'Book value', 'Status'], rows,
                            subtitle=f'As at {timezone.localdate():%d %b %Y}',
                            totals=['', 'Totals', '', '', '', '', _money(tc), _money(ta), _money(tb), ''],
                            right_cols=[6, 7, 8])
        data = self.get_serializer(qs, many=True).data
        active = [a for a in data if a['status'] == 'active']
        return Response({'results': data, 'totals': {
            'count': len(active), 'cost': str(sum((Decimal(a['cost']) for a in active), Z)),
            'accumulated': str(sum((Decimal(a['accumulated']) for a in active), Z)),
            'book_value': str(sum((Decimal(a['book_value']) for a in active), Z))}})

    def perform_create(self, serializer):
        _open(serializer.validated_data.get('purchase_date') or timezone.localdate())
        a = serializer.save(recorded_by=self.request.user)
        log_audit(self.request.user, 'asset.add', f'Added asset {a.tag} {a.name} ({_money(a.cost)})',
                  entity='FixedAsset', object_id=a.id)

    def perform_update(self, serializer):
        old = serializer.instance
        new_date = serializer.validated_data.get('purchase_date', old.purchase_date)
        if any(f in serializer.validated_data for f in FINANCIAL_FIELDS):
            _open(old.purchase_date, new_date)
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        a = self.get_object()
        if a.depreciations.exists():
            return Response({'detail': 'Depreciation has been charged on this asset. Record it as disposed or '
                                       'written off instead of deleting it.'}, status=400)
        _open(a.purchase_date)
        log_audit(request.user, 'asset.delete', f'Deleted asset {a.tag} {a.name}', entity='FixedAsset', object_id=a.id)
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['post'])
    def dispose(self, request, pk=None):
        a = self.get_object()
        if a.status != 'active':
            return Response({'detail': 'This asset has already been disposed of.'}, status=400)
        d = request.data
        day = parse_date(str(d.get('date') or '')) or timezone.localdate()
        if day < a.purchase_date:
            return Response({'detail': 'The disposal date is before the asset was bought.'}, status=400)
        _open(day)
        later = a.depreciations.filter(period__gt=fa.month_end(day)).order_by('period').first()
        if later:
            return Response({'detail': f'Depreciation was already charged for {later.period:%B %Y}. '
                                       'Undo that run first or use a later disposal date.'}, status=400)
        status = d.get('status') if d.get('status') in ('disposed', 'written_off') else 'disposed'
        try:
            proceeds = Decimal(str(d.get('proceeds') or 0))
        except InvalidOperation:
            return Response({'detail': 'Proceeds must be a number.'}, status=400)
        if proceeds < 0 or (status == 'written_off' and proceeds):
            return Response({'detail': 'Proceeds must be 0 or more (and 0 for a write-off).'}, status=400)
        acct = FinanceAccount.objects.filter(pk=d.get('account')).first() if d.get('account') else None
        a.status = status
        a.disposal_date = day
        a.disposal_proceeds = proceeds
        a.disposal_account = acct
        a.disposal_note = (d.get('note') or '')[:240]
        a.save()
        log_audit(request.user, 'asset.dispose', f'{a.get_status_display()}: {a.tag} {a.name} for {_money(proceeds)}',
                  entity='FixedAsset', object_id=a.id)
        return Response(FixedAssetSerializer(a).data)

    @action(detail=True, methods=['post'])
    def reinstate(self, request, pk=None):
        a = self.get_object()
        if a.status == 'active':
            return Response({'detail': 'This asset is in use already.'}, status=400)
        _open(a.disposal_date)
        a.status = 'active'
        a.disposal_date = None; a.disposal_proceeds = Z; a.disposal_account = None; a.disposal_note = ''
        a.save()
        log_audit(request.user, 'asset.reinstate', f'Reinstated {a.tag} {a.name}', entity='FixedAsset', object_id=a.id)
        return Response(FixedAssetSerializer(a).data)


def _period(request, key='period'):
    raw = request.data.get(key) if request.method == 'POST' else request.query_params.get(key)
    d = parse_date(str(raw or '')) if raw else None
    if not d and raw and len(str(raw)) == 7:  # 2026-11
        d = parse_date(f'{raw}-01')
    if not d:  # default: the last full month
        first = timezone.localdate().replace(day=1)
        d = date(first.year - 1, 12, 1) if first.month == 1 else date(first.year, first.month - 1, 1)
    return fa.month_end(d)


class DepreciationView(APIView):
    """GET ?period=YYYY-MM → what running that month would charge, plus past runs.
    POST {period} → run it. DELETE /<id>/ → undo the latest run."""
    permission_classes = [CanManageFinance]

    def get(self, request, pk=None):
        period = _period(request)
        rows = fa.preview(period)
        runs = [{'id': r.id, 'period': r.period, 'total': str(r.total), 'assets': r.n,
                 'run_by': r.run_by.full_name if r.run_by_id else '', 'created_at': r.created_at}
                for r in DepreciationRun.objects.select_related('run_by').annotate(n=Count('lines'))[:36]]
        behind = fa.months_behind(period)
        return Response({'period': period, 'already_run': DepreciationRun.objects.filter(period=period).exists(),
                         'later_run': DepreciationRun.objects.filter(period__gt=period).exists(),
                         'months_behind': [m for m in behind],
                         'preview': [{'id': x['asset'].id, 'tag': x['asset'].tag, 'name': x['asset'].name,
                                      'category': x['asset'].category.name, 'amount': str(x['amount']),
                                      'book_value': str(fa.book_value(x['asset']))} for x in rows],
                         'total': str(sum((x['amount'] for x in rows), Z)), 'runs': runs})

    def post(self, request):
        period = _period(request)
        if period > fa.month_end(timezone.localdate()):
            return Response({'detail': 'You cannot charge depreciation for a future month.'}, status=400)
        _open(period)
        if str(request.data.get('catch_up', '')).lower() in ('1', 'true', 'yes'):
            first = (fa.months_behind(period) or [period])[0]
            _open(first)
            runs = fa.catch_up(period, request.user)
            if not runs:
                return Response({'detail': 'Nothing to depreciate up to that month.'}, status=400)
            total = sum((r.total for r in runs), Z)
            log_audit(request.user, 'asset.depreciation', f'Depreciation caught up to {period:%B %Y}: {_money(total)}',
                      entity='DepreciationRun', object_id=runs[-1].id)
            return Response({'months': len(runs), 'total': str(total), 'period': period}, status=201)
        try:
            r = fa.run(period, request.user)
        except ValueError as e:
            return Response({'detail': str(e)}, status=400)
        if not r:
            return Response({'detail': f'Nothing to depreciate for {period:%B %Y}.'}, status=400)
        log_audit(request.user, 'asset.depreciation', f'Depreciation for {period:%B %Y}: {_money(r.total)}',
                  entity='DepreciationRun', object_id=r.id)
        return Response({'id': r.id, 'period': r.period, 'total': str(r.total), 'assets': r.lines.count()}, status=201)

    def delete(self, request, pk=None):
        r = DepreciationRun.objects.filter(pk=pk).first()
        if not r:
            return Response({'detail': 'Run not found.'}, status=404)
        if DepreciationRun.objects.filter(period__gt=r.period).exists():
            return Response({'detail': 'Undo the later months first.'}, status=400)
        if FixedAsset.objects.filter(depreciations__run=r).exclude(status='active').exists():
            return Response({'detail': 'An asset in this run has since been disposed of. Reinstate it first.'},
                            status=400)
        _open(r.period)
        log_audit(request.user, 'asset.depreciation', f'Undid depreciation for {r.period:%B %Y}',
                  entity='DepreciationRun', object_id=r.id)
        r.delete()
        return Response(status=204)


# =====================================================================
# Sibling discount
# =====================================================================
class SiblingRuleSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    applies_to_display = serializers.CharField(source='get_applies_to_display', read_only=True)

    class Meta:
        model = SiblingDiscountRule
        fields = ('id', 'child_number', 'kind', 'kind_display', 'value', 'applies_to', 'applies_to_display',
                  'is_active')

    def validate_child_number(self, v):
        if v < 2:
            raise serializers.ValidationError('The first child pays full fees: start from 2 (second child).')
        return v

    def validate(self, attrs):
        kind = attrs.get('kind', getattr(self.instance, 'kind', 'percent'))
        value = attrs.get('value', getattr(self.instance, 'value', Z))
        if value is None or value <= 0:
            raise serializers.ValidationError({'value': 'Give a discount above zero.'})
        if kind == 'percent' and value > 100:
            raise serializers.ValidationError({'value': 'A percentage cannot be more than 100.'})
        return attrs


class SiblingRuleViewSet(viewsets.ModelViewSet):
    queryset = SiblingDiscountRule.objects.all()
    serializer_class = SiblingRuleSerializer
    permission_classes = [AdminWriteFees]
    pagination_class = None

    def perform_create(self, serializer):
        r = serializer.save()
        log_audit(self.request.user, 'billing.sibling_rule', f'Sibling discount rule: {r}', entity='SiblingDiscountRule',
                  object_id=r.id)

    def perform_update(self, serializer):
        r = serializer.save()
        log_audit(self.request.user, 'billing.sibling_rule', f'Sibling discount rule changed: {r}',
                  entity='SiblingDiscountRule', object_id=r.id)


def _family_key(members):
    return '-'.join(str(m) for m in sorted(members))


class SiblingsView(APIView):
    """GET ?term= → families found and what each child gets; POST {term} → re-apply to that term's open bills."""
    permission_classes = [CanSeeFees]
    OPEN = ['draft', 'issued', 'partial', 'overdue']

    def get(self, request):
        idx = FamilyIndex()
        rules = list(SiblingDiscountRule.objects.filter(is_active=True))
        term = Term.objects.filter(pk=request.query_params.get('term')).first() if request.query_params.get('term') else None
        invs = {}
        if term:
            for inv in (Invoice.objects.filter(term=term).exclude(status='cancelled')
                        .prefetch_related('lines__fee_item')):
                invs[inv.student_id] = inv
        links = {l.student_id: l for l in FamilyLink.objects.all()}
        q = (request.query_params.get('q') or '').strip().lower()
        families, total_now, total_new = [], Z, Z
        for fam in idx.families:
            members = []
            for pos, sid in enumerate(fam, 1):
                s = idx.students[sid]
                rule = rule_for(pos, rules)
                m = {'id': s.id, 'name': s.full_name, 'admission_no': s.admission_no,
                     'class_name': s.school_class.name if s.school_class_id else '', 'date_of_birth': s.date_of_birth,
                     'position': pos, 'rule': (f"{rule.value}{'%' if rule.kind == 'percent' else ' GHS'}"
                                               f"{' of tuition' if rule.applies_to == 'tuition' else ''}") if rule else '',
                     'family_code': links[sid].family_code if sid in links else ''}
                inv = invs.get(sid)
                if inv:
                    lines = list(inv.lines.all())
                    new = rule.amount_for(discount_base(lines, rule)) if rule else Z
                    m['invoice'] = {'id': inv.id, 'number': inv.number, 'status': inv.status,
                                    'sibling_discount': str(inv.sibling_discount), 'would_be': str(new),
                                    'can_update': inv.status in self.OPEN}
                    total_now += inv.sibling_discount; total_new += new
                members.append(m)
            if q and not any(q in m['name'].lower() or q in m['admission_no'].lower() for m in members):
                continue
            families.append({'key': _family_key(fam), 'size': len(fam), 'members': members})
        excluded = [{'id': l.student_id, 'name': l.student.full_name, 'admission_no': l.student.admission_no,
                     'note': l.note} for l in FamilyLink.objects.filter(exclude=True).select_related('student')]
        from finance.models import FinanceSettings
        st = FinanceSettings.get()
        return Response({'families': families, 'excluded': excluded,
                         'rules': SiblingRuleSerializer(SiblingDiscountRule.objects.all(), many=True).data,
                         'order': st.sibling_order, 'stacks': st.sibling_stacks,
                         'students_in_families': sum(len(f) for f in idx.families),
                         'term': term.id if term else None,
                         'total_now': str(total_now), 'total_new': str(total_new)})

    def post(self, request):
        if not _is_admin(request) and not request.user.can_manage_finance():
            return Response({'detail': 'Only finance staff or an administrator can re-apply discounts.'}, status=403)
        term = Term.objects.filter(pk=request.data.get('term')).first()
        if not term:
            return Response({'detail': 'Choose a term.'}, status=400)
        idx = FamilyIndex()
        changed, skipped = [], 0
        with transaction.atomic():
            for inv in (Invoice.objects.filter(term=term, status__in=self.OPEN)
                        .select_related('student', 'term')):
                before_total, before_sib = inv.discount_amount, inv.sibling_discount
                try:
                    _open(inv.issue_date)
                except Exception:
                    skipped += 1
                    continue
                apply_discounts_to_invoice(inv, idx)
                if inv.discount_amount != before_total or inv.sibling_discount != before_sib:
                    changed.append({'number': inv.number, 'student': inv.student.full_name,
                                    'sibling_before': str(before_sib), 'sibling_now': str(inv.sibling_discount),
                                    'discount_now': str(inv.discount_amount)})
        log_audit(request.user, 'billing.sibling_apply',
                  f'Re-applied sibling discounts for {term}: {len(changed)} bills changed', entity='Invoice')
        return Response({'changed': changed, 'skipped_closed': skipped})


class FamilyLinkView(APIView):
    """POST {student, family_code, exclude, note} → set a student's manual family settings."""
    permission_classes = [AdminWriteFees]

    def post(self, request):
        s = Student.objects.filter(pk=request.data.get('student')).first()
        if not s:
            return Response({'detail': 'Student not found.'}, status=404)
        code = (request.data.get('family_code') or '').strip()[:30]
        exclude = bool(request.data.get('exclude'))
        note = (request.data.get('note') or '').strip()[:160]
        if not code and not exclude and not note:
            FamilyLink.objects.filter(student=s).delete()
        else:
            FamilyLink.objects.update_or_create(student=s, defaults={'family_code': code, 'exclude': exclude, 'note': note})
        log_audit(request.user, 'billing.family', f'Family settings for {s.full_name}: code "{code}", exclude={exclude}',
                  entity='Student', object_id=s.id)
        return Response({'ok': True, 'student': s.id, 'family_code': code, 'exclude': exclude, 'note': note})

    def get(self, request):
        sid = request.query_params.get('student')
        l = FamilyLink.objects.filter(student_id=sid).first()
        idx = FamilyIndex()
        fam = idx.family_of.get(int(sid)) if sid and sid.isdigit() else None
        return Response({'family_code': l.family_code if l else '', 'exclude': l.exclude if l else False,
                         'note': l.note if l else '',
                         'siblings': [{'id': x, 'name': idx.students[x].full_name, 'position': i + 1}
                                      for i, x in enumerate(fam or [])]})
