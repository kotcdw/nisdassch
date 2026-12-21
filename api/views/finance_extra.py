"""Finance module completion (Dec 2026 benchmark):

Fees: instalment plans, late fees, optional fees per student, cancel with reason,
refunds, student credit (advance payments / overpayments), per-payment receipts,
collections (cashier) report, debtor ageing.

Accounts: cash & bank accounts with cash book, transfers, reconciliation,
suppliers, expense approval and receipt attachments, budgets vs actual,
income & expenditure statement, period lock.
"""
from collections import OrderedDict, defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, Sum
from django.http import HttpResponse
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import filters, viewsets
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import SAFE_METHODS
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.filexport import download
from api.permissions import CanManageFinance, CanSeeFees
from api.serializers.billing import (
    CreditEntrySerializer, FeeInstallmentSerializer, LateFeeRuleSerializer, StudentFeeItemSerializer,
)
from api.serializers.finance import (
    BudgetSerializer, ExpenseSerializer, FinanceAccountSerializer, FinanceSettingsSerializer,
    ReconciliationSerializer, SupplierSerializer, TransferSerializer,
)
from billing.models import (
    CreditEntry, FeeInstallment, Invoice, LateFeeRule, Payment, Refund, StudentFeeItem, student_credit,
)
from billing.services import apply_credit, apply_late_fees, late_fee_candidates
from finance import ledger
from finance.models import (
    Budget, CanteenCollection, Expense, ExpenseType, FinanceAccount, FinanceSettings, Income, Reconciliation,
    Supplier, Transfer,
)
from schoolsettings.models import AcademicYear, Term
from students.models import Student

Z = Decimal('0')
CASH_METHODS = ('cash', 'momo', 'bank', 'cheque', 'card')
MAX_RECEIPT_BYTES = 5 * 1024 * 1024
RECEIPT_TYPES = {'.pdf': 'application/pdf', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png'}


def _dec(v, field='amount'):
    try:
        d = Decimal(str(v))
    except (InvalidOperation, TypeError, ValueError):
        raise DRFValidationError({'detail': f'Enter a valid {field}.'})
    if not d.is_finite():
        raise DRFValidationError({'detail': f'Enter a valid {field}.'})
    return d.quantize(Decimal('0.01'))


def _open(*dates):
    try:
        ledger.check_open(*dates)
    except DjangoValidationError as e:
        raise DRFValidationError({'detail': e.messages[0]})


def _dates(request):
    p = request.query_params
    d1 = parse_date(p.get('date_from') or '') if p.get('date_from') else None
    d2 = parse_date(p.get('date_to') or '') if p.get('date_to') else None
    term_id = p.get('term')
    if term_id and not (d1 or d2):
        t = Term.objects.filter(pk=term_id).first()
        if t:
            d1, d2 = t.start_date, t.end_date
    return d1, d2


def _span(d1, d2):
    return ' to '.join(x.strftime('%d %b %Y') for x in [d1, d2] if x) or 'All dates'


class AdminWriteFinance(CanManageFinance):
    """Finance staff read; school administrators change."""
    message = 'Only the head or an administrator can change this.'

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        return request.method in SAFE_METHODS or bool(getattr(request.user, 'is_school_admin', False))


# =====================================================================
# Fees & billing
# =====================================================================
class InvoiceCancelView(APIView):
    """POST {reason} → cancel (void) a bill that has no money on it."""
    permission_classes = [CanSeeFees]

    def post(self, request, pk):
        if not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'Cancelling a bill writes the money off, so the head or an administrator '
                                       'must do it.'}, status=403)
        inv = Invoice.objects.filter(pk=pk).select_related('student').first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        reason = (request.data.get('reason') or '').strip()
        if not reason:
            return Response({'detail': 'Give a reason for cancelling the bill.'}, status=400)
        if inv.status == 'cancelled':
            return Response({'detail': 'This bill is already cancelled.'}, status=400)
        if inv.amount_paid > 0:
            return Response({'detail': 'Money has been paid on this bill. Refund or move the payments first.'}, status=400)
        _open(inv.issue_date)
        inv.status = 'cancelled'
        inv.cancel_reason = reason[:240]
        inv.cancelled_at = timezone.now()
        inv.cancelled_by = request.user
        inv.save(update_fields=['status', 'cancel_reason', 'cancelled_at', 'cancelled_by', 'updated_at'])
        log_audit(request.user, 'invoice.cancel', f'Cancelled {inv.number} ({inv.student.full_name}): {reason}',
                  entity='invoice', object_id=inv.id)
        return Response({'ok': True, 'status': inv.status})


class InvoiceApplyCreditView(APIView):
    """POST → pay this bill from the student's credit."""
    permission_classes = [CanSeeFees]

    def post(self, request, pk):
        inv = Invoice.objects.filter(pk=pk).select_related('student').first()
        if not inv:
            return Response({'detail': 'Invoice not found.'}, status=404)
        if student_credit(inv.student_id) <= 0:
            return Response({'detail': f'{inv.student.full_name} has no credit.'}, status=400)
        if inv.balance <= 0:
            return Response({'detail': 'This bill has nothing to pay.'}, status=400)
        used = apply_credit(inv, request.user)
        log_audit(request.user, 'credit.applied', f'GHS {used:,.2f} of credit used on {inv.number}',
                  entity='invoice', object_id=inv.id)
        return Response({'ok': True, 'used': used, 'balance': inv.balance, 'credit_left': student_credit(inv.student_id)})


class PaymentRefundView(APIView):
    """POST {amount, reason, method, reference?} → give money back on a payment.
    method 'credit' keeps it on the student's account instead of paying it out."""
    permission_classes = [CanSeeFees]

    @transaction.atomic
    def post(self, request, pk):
        p = Payment.objects.select_for_update().filter(pk=pk).select_related('invoice__student').first()
        if not p:
            return Response({'detail': 'Payment not found.'}, status=404)
        if p.status != 'completed':
            return Response({'detail': 'Only completed payments can be refunded.'}, status=400)
        if p.method == 'credit':
            return Response({'detail': 'This was paid from student credit. Delete the payment to give the credit back.'}, status=400)
        amount = _dec(request.data.get('amount'))
        reason = (request.data.get('reason') or '').strip()
        method = request.data.get('method') or p.method
        if amount <= 0:
            return Response({'detail': 'Amount must be more than zero.'}, status=400)
        left = p.amount - p.refunded
        if amount > left:
            return Response({'detail': f'You can refund at most GHS {left:,.2f} on this payment.'}, status=400)
        if not reason:
            return Response({'detail': 'Give a reason for the refund.'}, status=400)
        if method not in CASH_METHODS + ('credit',):
            return Response({'detail': 'Unknown refund method.'}, status=400)
        if method != 'credit' and not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'Paying money back out needs the head or an administrator. You can refund '
                                       'to the student\'s credit instead.'}, status=403)
        _open(timezone.localdate())
        r = Refund.objects.create(payment=p, amount=amount, method=method, reason=reason[:240],
                                  reference=(request.data.get('reference') or '')[:80], refunded_by=request.user)
        if method == 'credit':
            CreditEntry.objects.create(student=p.invoice.student, kind=CreditEntry.Kind.REFUND, amount=amount,
                                       invoice=p.invoice, payment=p, created_by=request.user,
                                       note=f'Refund on {p.receipt_no}: {reason}'[:240])
        p.invoice.recompute_totals()
        log_audit(request.user, 'payment.refund',
                  f'Refunded GHS {amount:,.2f} on {p.receipt_no} ({p.invoice.student.full_name}) by {r.get_method_display()}',
                  entity='Payment', object_id=p.id, details={'reason': reason})
        return Response({'ok': True, 'refund': r.id, 'invoice_balance': p.invoice.balance}, status=201)


class PaymentReceiptPDFView(APIView):
    """GET /payments/<id>/receipt/ → official receipt PDF for one payment."""
    permission_classes = [CanSeeFees]

    def get(self, request, pk):
        from api.pdf import payment_receipt_pdf
        p = Payment.objects.select_related('invoice__student__school_class', 'invoice__term', 'received_by').filter(pk=pk).first()
        if not p:
            return Response({'detail': 'Payment not found.'}, status=404)
        from api.docx_story import document_response
        return document_response(request, lambda: payment_receipt_pdf(p), f'receipt-{p.receipt_no or p.id}', inline=True)


class StudentCreditView(APIView):
    """GET → a student's credit balance and history.
    POST {kind: deposit|payout|adjustment, amount, method?, reference?, note?}."""
    permission_classes = [CanSeeFees]

    def get(self, request, pk):
        s = Student.objects.filter(pk=pk).first()
        if not s:
            return Response({'detail': 'Student not found.'}, status=404)
        entries = CreditEntry.objects.filter(student=s).select_related('invoice', 'created_by')
        return Response({'student': {'id': s.id, 'full_name': s.full_name, 'admission_no': s.admission_no},
                         'balance': student_credit(s.id),
                         'entries': CreditEntrySerializer(entries, many=True).data})

    @transaction.atomic
    def post(self, request, pk):
        s = Student.objects.select_for_update().filter(pk=pk).first()
        if not s:
            return Response({'detail': 'Student not found.'}, status=404)
        kind = request.data.get('kind') or 'deposit'
        amount = _dec(request.data.get('amount'))
        method = request.data.get('method') or ''
        note = (request.data.get('note') or '').strip()[:240]
        if kind not in ('deposit', 'payout', 'adjustment'):
            return Response({'detail': 'Unknown kind.'}, status=400)
        if kind in ('deposit', 'payout'):
            if amount <= 0:
                return Response({'detail': 'Amount must be more than zero.'}, status=400)
            if method not in CASH_METHODS:
                return Response({'detail': 'Choose how the money was paid.'}, status=400)
        if kind == 'payout' and not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'Paying credit out in cash needs the head or an administrator.'}, status=403)
        if kind == 'payout':
            bal = student_credit(s.id)
            if amount > bal:
                return Response({'detail': f'The student only has GHS {bal:,.2f} of credit.'}, status=400)
            amount = -amount
        if kind == 'adjustment':
            if not getattr(request.user, 'is_school_admin', False):
                return Response({'detail': 'Only the head or an administrator can adjust credit.'}, status=403)
            if amount == 0 or not note:
                return Response({'detail': 'Enter a non-zero amount and a note.'}, status=400)
            if student_credit(s.id) + amount < 0:
                return Response({'detail': 'Credit cannot go below zero.'}, status=400)
        _open(timezone.localdate())
        e = CreditEntry.objects.create(student=s, kind=kind, amount=amount, method=method if kind != 'adjustment' else '',
                                       reference=(request.data.get('reference') or '')[:80], note=note,
                                       created_by=request.user)
        used = Z
        if kind == 'deposit' and str(request.data.get('apply', 'true')).lower() not in ('false', '0', 'no'):
            for inv in Invoice.objects.filter(student=s, status__in=['issued', 'partial', 'overdue']).order_by('issue_date', 'id'):
                used += apply_credit(inv, request.user)
                if student_credit(s.id) <= 0:
                    break
        log_audit(request.user, f'credit.{kind}', f'{e.get_kind_display()} GHS {abs(amount):,.2f} for {s.full_name}',
                  entity='Student', object_id=s.id, details={'used_on_bills': str(used)})
        return Response({'ok': True, 'entry': CreditEntrySerializer(e).data, 'used_on_bills': used,
                         'balance': student_credit(s.id)}, status=201)


class StudentFeeItemViewSet(viewsets.ModelViewSet):
    """Students who take optional fees. ?student= ?fee_item=  POST {student, fee_item} or
    POST bulk/ {fee_item, students:[ids]} / {fee_item, school_class}."""
    queryset = StudentFeeItem.objects.select_related('student__school_class', 'fee_item').all()
    serializer_class = StudentFeeItemSerializer
    permission_classes = [CanSeeFees]
    pagination_class = None
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('student'):
            qs = qs.filter(student_id=p['student'])
        if p.get('fee_item'):
            qs = qs.filter(fee_item_id=p['fee_item'])
        return qs


class StudentFeeItemBulkView(APIView):
    """POST {fee_item, students: [ids]} or {fee_item, school_class} → opt students in (skips ones already in)."""
    permission_classes = [CanSeeFees]

    def post(self, request):
        from billing.models import FeeItem
        f = FeeItem.objects.filter(pk=request.data.get('fee_item'), is_optional=True).first()
        if not f:
            return Response({'detail': 'Choose an optional fee item.'}, status=400)
        qs = Student.objects.filter(is_active=True)
        if request.data.get('school_class'):
            qs = qs.filter(school_class_id=request.data['school_class'])
        elif request.data.get('students'):
            qs = qs.filter(id__in=[int(x) for x in request.data['students'] if str(x).isdigit()])
        else:
            return Response({'detail': 'Choose students or a class.'}, status=400)
        have = set(StudentFeeItem.objects.filter(fee_item=f).values_list('student_id', flat=True))
        new = [StudentFeeItem(student=s, fee_item=f) for s in qs if s.id not in have]
        StudentFeeItem.objects.bulk_create(new)
        return Response({'ok': True, 'added': len(new)})


class FeeInstallmentViewSet(viewsets.ModelViewSet):
    queryset = FeeInstallment.objects.select_related('term__academic_year').all()
    serializer_class = FeeInstallmentSerializer
    permission_classes = [CanSeeFees]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('term'):
            qs = qs.filter(term_id=self.request.query_params['term'])
        return qs


class LateFeeRuleViewSet(viewsets.ModelViewSet):
    queryset = LateFeeRule.objects.all()
    serializer_class = LateFeeRuleSerializer
    permission_classes = [CanSeeFees]
    pagination_class = None

    def destroy(self, request, *args, **kwargs):
        if self.get_object().charges.exists():
            return Response({'detail': 'Fines were charged with this rule. Switch it off instead.'}, status=400)
        return super().destroy(request, *args, **kwargs)


class LateFeeApplyView(APIView):
    """GET → preview what would be charged today. POST → charge it (never twice for the same due date)."""
    permission_classes = [CanSeeFees]

    @staticmethod
    def _row(c):
        inv = c['invoice']
        return {'invoice': inv.id, 'number': inv.number, 'student': inv.student.full_name,
                'admission_no': inv.student.admission_no, 'rule': c['rule'].name,
                'due': c['installment'].label if c['installment'] else 'Bill due date',
                'due_date': c['due_date'], 'behind': c['behind'], 'amount': c['amount']}

    def get(self, request):
        rows = [self._row(c) for c in late_fee_candidates()]
        return Response({'count': len(rows), 'total': sum((r['amount'] for r in rows), Z), 'rows': rows})

    def post(self, request):
        _open(timezone.localdate())
        done = apply_late_fees()
        total = sum((c['amount'] for c in done), Z)
        log_audit(request.user, 'fees.late_fees', f'Late fees charged on {len(done)} bill(s), GHS {total:,.2f}',
                  entity='invoice', object_id='')
        return Response({'ok': True, 'charged': len(done), 'total': total, 'rows': [self._row(c) for c in done]})


class CollectionsReportView(APIView):
    """Fee money received, for the cashier's day-end and the bursar.

    GET ?date_from&date_to&group=detail|day|method|cashier|class|term &file=csv|xlsx|pdf
    """
    permission_classes = [CanSeeFees]
    GROUPS = {'detail', 'day', 'method', 'cashier', 'class', 'term'}

    def get(self, request):
        p = request.query_params
        group = p.get('group', 'detail')
        if group not in self.GROUPS:
            return Response({'detail': 'Unknown grouping.'}, status=400)
        d1, d2 = _dates(request)
        if not d1 and not d2 and not p.get('all'):
            d1 = d2 = timezone.localdate()
        pays = Payment.objects.filter(status='completed').select_related(
            'invoice__student__school_class', 'invoice__term__academic_year', 'received_by')
        credit = CreditEntry.objects.filter(kind__in=['deposit', 'overpayment']).select_related('student__school_class', 'created_by')
        refunds = Refund.objects.select_related('payment__invoice__student__school_class', 'payment__invoice__term', 'refunded_by')
        if d1:
            pays = pays.filter(paid_at__date__gte=d1); credit = credit.filter(created_at__date__gte=d1)
            refunds = refunds.filter(refunded_at__date__gte=d1)
        if d2:
            pays = pays.filter(paid_at__date__lte=d2); credit = credit.filter(created_at__date__lte=d2)
            refunds = refunds.filter(refunded_at__date__lte=d2)
        if p.get('cashier'):
            pays = pays.filter(received_by_id=p['cashier']); credit = credit.filter(created_by_id=p['cashier'])
            refunds = refunds.filter(refunded_by_id=p['cashier'])
        lines = []
        for x in pays:
            s = x.invoice.student
            lines.append({'date': timezone.localtime(x.paid_at), 'receipt_no': x.receipt_no, 'student': s.full_name,
                          'admission_no': s.admission_no, 'class_name': s.school_class.name if s.school_class_id else '',
                          'term': str(x.invoice.term), 'invoice': x.invoice.number, 'method': x.get_method_display(),
                          'reference': x.reference, 'cashier': x.received_by.full_name if x.received_by_id else 'Online / system',
                          'amount': x.amount, 'kind': 'Fees' if x.method != 'credit' else 'Paid from credit'})
        for c in credit:
            s = c.student
            lines.append({'date': timezone.localtime(c.created_at), 'receipt_no': c.receipt_no, 'student': s.full_name,
                          'admission_no': s.admission_no, 'class_name': s.school_class.name if s.school_class_id else '',
                          'term': '', 'invoice': '', 'method': c.get_method_display(), 'reference': c.reference,
                          'cashier': c.created_by.full_name if c.created_by_id else '', 'amount': c.amount,
                          'kind': c.get_kind_display()})
        for r in refunds:
            s = r.payment.invoice.student
            lines.append({'date': timezone.localtime(r.refunded_at), 'receipt_no': r.payment.receipt_no, 'student': s.full_name,
                          'admission_no': s.admission_no, 'class_name': s.school_class.name if s.school_class_id else '',
                          'term': str(r.payment.invoice.term), 'invoice': r.payment.invoice.number,
                          'method': r.get_method_display(), 'reference': r.reference,
                          'cashier': r.refunded_by.full_name if r.refunded_by_id else '', 'amount': -r.amount,
                          'kind': 'Refund'})
        lines.sort(key=lambda r: r['date'])
        # cash = money that really moved (credit-paid bills and refunds to credit are not cash)
        cash = sum((l['amount'] for l in lines if l['kind'] != 'Paid from credit' and not
                    (l['kind'] == 'Refund' and l['method'] == 'Student credit')), Z)
        by_method = defaultdict(lambda: Z)
        for l in lines:
            by_method[l['method']] += l['amount']
        key = {'day': lambda l: l['date'].strftime('%Y-%m-%d'), 'method': lambda l: l['method'],
               'cashier': lambda l: l['cashier'], 'class': lambda l: l['class_name'] or 'No class',
               'term': lambda l: l['term'] or 'Advance / credit'}.get(group)
        groups = []
        if key:
            g = OrderedDict()
            for l in lines:
                k = key(l)
                row = g.setdefault(k, {'label': k, 'count': 0, 'amount': Z})
                row['count'] += 1
                row['amount'] += l['amount']
            groups = sorted(g.values(), key=lambda r: r['label'])
        fmt = p.get('file')
        if fmt:
            span = _span(d1, d2)
            if key:
                return download(fmt, f'collections-by-{group}', f'Fee collections by {group}', [group.title(), 'Receipts', 'Amount'],
                                [[r['label'], r['count'], r['amount']] for r in groups], subtitle=span,
                                totals=['Total', sum(r['count'] for r in groups), sum((r['amount'] for r in groups), Z)],
                                right_cols=[1, 2])
            headers = ['Date', 'Receipt', 'Student', 'Class', 'Bill', 'Kind', 'Method', 'Reference', 'Cashier', 'Amount']
            table = [[l['date'].strftime('%d %b %Y %H:%M'), l['receipt_no'], l['student'], l['class_name'], l['invoice'],
                      l['kind'], l['method'], l['reference'], l['cashier'], l['amount']] for l in lines]
            return download(fmt, 'collections', 'Fee collections', headers, table, subtitle=span,
                            totals=['Total'] + [''] * 8 + [sum((l['amount'] for l in lines), Z)], right_cols=[9])
        return Response({'date_from': d1, 'date_to': d2, 'group': group, 'count': len(lines),
                         'total': sum((l['amount'] for l in lines), Z), 'cash_total': cash,
                         'by_method': [{'method': k, 'amount': v} for k, v in sorted(by_method.items())],
                         'groups': groups, 'lines': lines if group == 'detail' else []})


# =====================================================================
# Accounts
# =====================================================================
class _LockedViewSet(viewsets.ModelViewSet):
    date_field = 'date'

    def perform_create(self, serializer):
        _open(serializer.validated_data.get(self.date_field) or timezone.localdate())
        serializer.save()

    def perform_update(self, serializer):
        _open(getattr(serializer.instance, self.date_field), serializer.validated_data.get(self.date_field))
        serializer.save()

    def perform_destroy(self, instance):
        _open(getattr(instance, self.date_field))
        instance.delete()


class FinanceAccountViewSet(viewsets.ModelViewSet):
    queryset = FinanceAccount.objects.all()
    serializer_class = FinanceAccountSerializer
    permission_classes = [AdminWriteFinance]
    pagination_class = None

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        if self.request.method in SAFE_METHODS:
            ctx['balances'] = ledger.balances()
        return ctx

    def list(self, request, *args, **kwargs):
        resp = super().list(request, *args, **kwargs)
        bal = ledger.balances()
        unassigned = bal.get(None, Z)
        return Response({'accounts': resp.data, 'unassigned': unassigned,
                         'total': sum((v for v in bal.values()), Z)})

    def destroy(self, request, *args, **kwargs):
        a = self.get_object()
        if (a.incomes.exists() or a.expenses.exists() or a.canteen_collections.exists()
                or a.transfers_in.exists() or a.transfers_out.exists()):
            return Response({'detail': 'Entries are recorded against this account. Switch it off instead.'}, status=400)
        return super().destroy(request, *args, **kwargs)


class CashBookView(APIView):
    """GET /finance/accounts/<id>/book/?date_from&date_to&file= → running-balance cash book."""
    permission_classes = [CanManageFinance]

    def get(self, request, pk):
        a = FinanceAccount.objects.filter(pk=pk).first()
        if not a:
            return Response({'detail': 'Account not found.'}, status=404)
        d1, d2 = _dates(request)
        book = ledger.cash_book(a, d1, d2)
        fmt = request.query_params.get('file')
        if fmt:
            rows = [[l['date'].isoformat(), l['ref'], l['description'], l['money_in'] or '', l['money_out'] or '', l['balance']]
                    for l in book['lines']]
            rows.insert(0, ['', '', 'Opening balance', '', '', book['opening']])
            return download(fmt, f'cash-book-{a.id}', f'Cash book — {a.name}', ['Date', 'Ref', 'Description', 'In', 'Out', 'Balance'],
                            rows, subtitle=_span(d1, d2), totals=['Total', '', 'Closing balance', book['money_in'], book['money_out'], book['closing']],
                            right_cols=[3, 4, 5])
        return Response({'account': FinanceAccountSerializer(a).data, **book})


class TransferViewSet(_LockedViewSet):
    queryset = Transfer.objects.select_related('from_account', 'to_account', 'recorded_by').all()
    serializer_class = TransferSerializer
    permission_classes = [CanManageFinance]

    def perform_create(self, serializer):
        _open(serializer.validated_data.get('date') or timezone.localdate())
        t = serializer.save(recorded_by=self.request.user)
        log_audit(self.request.user, 'finance.transfer', f'Moved GHS {t.amount:,.2f} from {t.from_account} to {t.to_account}',
                  entity='Transfer', object_id=t.id)


class ReconciliationViewSet(viewsets.ModelViewSet):
    """POST {account, statement_date, statement_balance, notes} → saves the book balance on that date
    and the difference. GET ?account= lists past reconciliations."""
    queryset = Reconciliation.objects.select_related('account', 'done_by').all()
    serializer_class = ReconciliationSerializer
    permission_classes = [CanManageFinance]
    pagination_class = None
    http_method_names = ['get', 'post', 'delete']

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get('account'):
            qs = qs.filter(account_id=self.request.query_params['account'])
        return qs

    def perform_destroy(self, instance):
        from rest_framework.exceptions import PermissionDenied
        if not getattr(self.request.user, 'is_school_admin', False):
            raise PermissionDenied('Only the head or an administrator can remove a reconciliation.')
        log_audit(self.request.user, 'finance.reconcile.delete', f'Removed reconciliation of {instance.account} '
                  f'on {instance.statement_date}', entity='Reconciliation', object_id=instance.id)
        instance.delete()

    def perform_create(self, serializer):
        a = serializer.validated_data['account']; d = serializer.validated_data['statement_date']
        book = ledger.balances(d).get(a.id, a.opening_balance)
        r = serializer.save(book_balance=book, done_by=self.request.user)
        log_audit(self.request.user, 'finance.reconcile',
                  f'Reconciled {a.name} on {d}: statement {r.statement_balance}, books {book}, difference {r.difference}',
                  entity='Reconciliation', object_id=r.id)


class SupplierViewSet(viewsets.ModelViewSet):
    queryset = Supplier.objects.all()
    serializer_class = SupplierSerializer
    permission_classes = [CanManageFinance]
    pagination_class = None
    filter_backends = [filters.SearchFilter]
    search_fields = ['name', 'contact_person', 'phone', 'tin']

    def destroy(self, request, *args, **kwargs):
        if Expense.all_objects.filter(supplier=self.get_object()).exists():
            return Response({'detail': 'Expenses are recorded for this supplier. Switch it off instead.'}, status=400)
        return super().destroy(request, *args, **kwargs)


class ExpenseDecisionView(APIView):
    """POST {action: approve|reject, note?} → head/admin decide on an expense request."""
    permission_classes = [CanManageFinance]

    def post(self, request, pk):
        if not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'Only the head or an administrator can approve expenses.'}, status=403)
        e = Expense.all_objects.filter(pk=pk).select_related('expense_type').first()
        if not e:
            return Response({'detail': 'Expense not found.'}, status=404)
        if e.recorded_by_id == request.user.id:
            return Response({'detail': 'You recorded this expense, so someone else (the head, an administrator '
                                       'or the Super Administrator) must approve it.'}, status=403)
        action = request.data.get('action')
        if action not in ('approve', 'reject'):
            return Response({'detail': 'Choose approve or reject.'}, status=400)
        note = (request.data.get('note') or '').strip()[:240]
        if action == 'reject' and not note:
            return Response({'detail': 'Say why the expense is rejected.'}, status=400)
        _open(e.date)
        e.status = 'approved' if action == 'approve' else 'rejected'
        e.approved_by = request.user
        e.approved_at = timezone.now()
        e.decision_note = note
        e.save(update_fields=['status', 'approved_by', 'approved_at', 'decision_note'])
        log_audit(request.user, f'expense.{action}', f'{e.get_status_display()}: {e.expense_type.name} GHS {e.amount:,.2f}',
                  entity='Expense', object_id=e.id, details={'note': note})
        if e.recorded_by_id and e.recorded_by_id != request.user.id:
            from api.notifications import queue_notification
            queue_notification(user_id=e.recorded_by_id, title=f'Expense {e.get_status_display().lower()}',
                               body=f'{e.expense_type.name} · GHS {e.amount:,.2f}' + (f' — {note}' if note else ''),
                               kind='finance')
        return Response(ExpenseSerializer(e).data)


class ExpenseReceiptView(APIView):
    """GET the attached receipt, POST a new one (PDF/JPG/PNG, 5 MB), DELETE it."""
    permission_classes = [CanManageFinance]

    def _get(self, pk):
        return Expense.all_objects.filter(pk=pk).first()

    def get(self, request, pk):
        e = self._get(pk)
        if not e or not e.receipt:
            return Response({'detail': 'No receipt attached.'}, status=404)
        import os
        ext = os.path.splitext(e.receipt.name)[1].lower()
        try:
            with e.receipt.open('rb') as fh:
                data = fh.read()
        except Exception:
            return Response({'detail': 'The receipt file is missing.'}, status=404)
        resp = HttpResponse(data, content_type=RECEIPT_TYPES.get(ext, 'application/octet-stream'))
        resp['Content-Disposition'] = f'inline; filename="expense-{e.id}-receipt{ext}"'
        resp['Cache-Control'] = 'private, no-store'
        resp['X-Content-Type-Options'] = 'nosniff'
        return resp

    def post(self, request, pk):
        import os
        e = self._get(pk)
        if not e:
            return Response({'detail': 'Expense not found.'}, status=404)
        up = request.FILES.get('file') or request.FILES.get('receipt')
        if not up:
            return Response({'detail': 'Choose a file.'}, status=400)
        ext = os.path.splitext(up.name)[1].lower()
        if ext not in RECEIPT_TYPES:
            return Response({'detail': 'Use a PDF, JPG or PNG file.'}, status=400)
        if up.size > MAX_RECEIPT_BYTES:
            return Response({'detail': 'The file is larger than 5 MB.'}, status=400)
        head = up.read(8); up.seek(0)
        ok = (head.startswith(b'%PDF') if ext == '.pdf' else
              head.startswith(b'\x89PNG') if ext == '.png' else head.startswith(b'\xff\xd8'))
        if not ok:
            return Response({'detail': 'That file does not look like a real PDF, JPG or PNG.'}, status=400)
        _open(e.date)
        if e.receipt and e.status == 'approved' and not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'This approved expense already has a receipt. Only the head or an '
                                       'administrator can replace it.'}, status=403)
        if e.receipt:
            e.receipt.delete(save=False)
        e.receipt.save(up.name, up, save=True)
        log_audit(request.user, 'expense.receipt', f'Attached a receipt to expense #{e.id}', entity='Expense', object_id=e.id)
        return Response({'has_receipt': True})

    def delete(self, request, pk):
        e = self._get(pk)
        if not e:
            return Response({'detail': 'Expense not found.'}, status=404)
        if e.status == 'approved' and not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'The receipt of an approved expense is evidence. Only the head or an '
                                       'administrator can remove it.'}, status=403)
        _open(e.date)
        if e.receipt:
            e.receipt.delete(save=True)
        return Response(status=204)


class BudgetViewSet(viewsets.ModelViewSet):
    queryset = Budget.objects.select_related('expense_type', 'term__academic_year', 'academic_year').all()
    serializer_class = BudgetSerializer
    permission_classes = [AdminWriteFinance]
    pagination_class = None

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get('term'):
            qs = qs.filter(term_id=p['term'])
        if p.get('year'):
            qs = qs.filter(academic_year_id=p['year'])
        return qs


def _year_range(year):
    terms = list(year.terms.all())
    if terms:
        return min(t.start_date for t in terms), max(t.end_date for t in terms)
    return getattr(year, 'start_date', None), getattr(year, 'end_date', None)


class BudgetReportView(APIView):
    """GET ?term= or ?year= (&file=) → budget against actual spending per expense type."""
    permission_classes = [CanManageFinance]

    def get(self, request):
        p = request.query_params
        term = Term.objects.filter(pk=p.get('term')).select_related('academic_year').first() if p.get('term') else None
        year = AcademicYear.objects.filter(pk=p.get('year')).first() if p.get('year') else None
        if not term and not year:
            term = Term.objects.filter(is_current=True).select_related('academic_year').first()
        if not term and not year:
            return Response({'detail': 'Choose a term or a year.'}, status=400)
        if term:
            budgets = Budget.objects.filter(term=term)
            d1, d2 = term.start_date, term.end_date
            spent_qs = Expense.objects.filter(Q(term=term) | Q(term__isnull=True, date__gte=d1, date__lte=d2))
            label = f'{term.get_name_display()} {term.academic_year.name}'
        else:
            budgets = Budget.objects.filter(academic_year=year)
            d1, d2 = _year_range(year)
            spent_qs = Expense.objects.filter(Q(term__academic_year=year) |
                                              Q(term__isnull=True, date__gte=d1, date__lte=d2) if d1 and d2 else Q(term__academic_year=year))
            label = f'Academic year {year.name}'
        spent = {r['expense_type_id']: r['t'] for r in spent_qs.values('expense_type_id').annotate(t=Sum('amount'))}
        bmap = {b.expense_type_id: b for b in budgets}
        rows = []
        for t in ExpenseType.objects.filter(Q(id__in=bmap.keys()) | Q(id__in=spent.keys())).order_by('name'):
            b = bmap.get(t.id)
            budget = b.amount if b else Z
            actual = spent.get(t.id) or Z
            rows.append({'expense_type': t.id, 'name': t.name, 'budget_id': b.id if b else None, 'budget': budget,
                         'actual': actual, 'remaining': budget - actual,
                         'used_pct': round(float(actual) * 100 / float(budget)) if budget else None,
                         'over': actual > budget})
        tb = sum((r['budget'] for r in rows), Z); ta = sum((r['actual'] for r in rows), Z)
        if p.get('file'):
            return download(p['file'], 'budget-vs-actual', f'Budget vs actual — {label}',
                            ['Expense type', 'Budget', 'Spent', 'Remaining', 'Used %'],
                            [[r['name'], r['budget'], r['actual'], r['remaining'], '' if r['used_pct'] is None else f"{r['used_pct']}%"] for r in rows],
                            totals=['Total', tb, ta, tb - ta, f'{round(float(ta) * 100 / float(tb))}%' if tb else ''],
                            right_cols=[1, 2, 3, 4])
        return Response({'label': label, 'term': term.id if term else None, 'year': year.id if year else None,
                         'rows': rows, 'budget': tb, 'actual': ta, 'remaining': tb - ta})


class IncomeStatementView(APIView):
    """Income & expenditure statement (cash basis) for dates or a term, with account balances.

    GET ?date_from&date_to | ?term= (&payroll=0 to leave HR payroll out) (&file=)
    """
    permission_classes = [CanManageFinance]

    def get(self, request):
        from hr.models import PayrollRun
        p = request.query_params
        d1, d2 = _dates(request)
        income = OrderedDict()
        for _d, label, amt, _m in ledger.fee_cash_lines(d1, d2):
            income[label] = income.get(label, Z) + amt
        inc = Income.objects.all(); can = CanteenCollection.objects.all(); exp = Expense.objects.all()
        if d1:
            inc = inc.filter(date__gte=d1); can = can.filter(date__gte=d1); exp = exp.filter(date__gte=d1)
        if d2:
            inc = inc.filter(date__lte=d2); can = can.filter(date__lte=d2); exp = exp.filter(date__lte=d2)
        for r in inc.values('income_type__name').annotate(t=Sum('amount')).order_by('income_type__name'):
            income[r['income_type__name']] = income.get(r['income_type__name'], Z) + r['t']
        canteen = can.aggregate(t=Sum('amount'))['t']
        if canteen:
            income['Canteen'] = income.get('Canteen', Z) + canteen
        expenses = OrderedDict((r['expense_type__name'], r['t']) for r in
                               exp.values('expense_type__name').annotate(t=Sum('amount')).order_by('expense_type__name'))
        payroll = Z
        if p.get('payroll', '1') not in ('0', 'false', 'no'):
            for run in PayrollRun.objects.all():
                d = date(run.year, run.month, 1)
                if (d1 and d < d1.replace(day=1)) or (d2 and d > d2):
                    continue
                payroll += (run.total_gross or Z) + (run.total_employer_ssnit or Z)
            if payroll:
                expenses['Salaries & wages (payroll, incl. employer SSNIT)'] = payroll
        ti = sum(income.values(), Z); te = sum(expenses.values(), Z)
        bal = ledger.balances(d2)
        accts = [{'name': a.name, 'kind': a.get_kind_display(), 'balance': bal.get(a.id, a.opening_balance)}
                 for a in FinanceAccount.objects.all()]
        if bal.get(None):
            accts.append({'name': 'Not linked to an account', 'kind': '', 'balance': bal[None]})
        billed = None
        if p.get('term'):
            agg = Invoice.objects.filter(term_id=p['term']).exclude(status__in=['draft', 'cancelled']).aggregate(
                t=Sum('total_amount'), d=Sum('discount_amount'), pd=Sum('amount_paid'))
            billed = {'billed': (agg['t'] or Z) - (agg['d'] or Z), 'paid': agg['pd'] or Z,
                      'owing': (agg['t'] or Z) - (agg['d'] or Z) - (agg['pd'] or Z)}
        fmt = p.get('file')
        if fmt:
            rows = [['INCOME', '']] + [[k, v] for k, v in income.items()] + [['Total income', ti], ['', ''], ['EXPENDITURE', '']]
            rows += [[k, v] for k, v in expenses.items()] + [['Total expenditure', te], ['', '']]
            rows += [['ACCOUNT BALANCES', '']] + [[a['name'], a['balance']] for a in accts]
            return download(fmt, 'income-and-expenditure', 'Income & expenditure statement', ['Item', 'Amount (GHS)'], rows,
                            subtitle=_span(d1, d2), totals=['Surplus / (deficit)', ti - te], right_cols=[1])
        return Response({'date_from': d1, 'date_to': d2,
                         'income': [{'name': k, 'amount': v} for k, v in income.items()],
                         'expenses': [{'name': k, 'amount': v} for k, v in expenses.items()],
                         'total_income': ti, 'total_expenses': te, 'surplus': ti - te, 'payroll': payroll,
                         'accounts': accts, 'fees_billed': billed,
                         'pending_expenses': Expense.all_objects.filter(status='pending').count()})


class FinanceSettingsView(APIView):
    """GET / PATCH {lock_date, approval_threshold} (PATCH: head and administrators)."""
    permission_classes = [CanManageFinance]

    def get(self, request):
        return Response(FinanceSettingsSerializer(FinanceSettings.get()).data)

    def patch(self, request):
        if not getattr(request.user, 'is_school_admin', False):
            return Response({'detail': 'Only the head or an administrator can change these settings.'}, status=403)
        s = FinanceSettings.get()
        ser = FinanceSettingsSerializer(s, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        log_audit(request.user, 'finance.settings', f'Finance settings changed: {dict(request.data)}',
                  entity='FinanceSettings', object_id=1)
        return Response(ser.data)
