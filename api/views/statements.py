"""Debtors list and per-student fee statements."""
from decimal import Decimal

from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from api.filexport import download
from api.permissions import CanSeeFees
from api.scoping import request_campus_id
from api.views.exports import debtor_rows
from billing.models import Invoice, Payment, FeeDiscount, student_credit
from students.models import Student


class DebtorsView(APIView):
    """GET → students with money owing. ?class=&term=&min=  (&file=pdf|xlsx|csv to download)."""
    permission_classes = [CanSeeFees]

    def get(self, request):
        rows, total = debtor_rows(request, request_campus_id(request))
        fmt = request.query_params.get('file')
        if fmt:
            if request.query_params.get('ageing'):
                keys = ['not_due', 'd0_30', 'd31_60', 'd61_90', 'd90_plus']
                headers = ['Student', 'Admission no', 'Class', 'Not yet due', '0-30 days', '31-60 days',
                           '61-90 days', 'Over 90 days', 'Owing']
                table = [[r['student'], r['admission_no'], r['class_name']] + [r[k] for k in keys] + [r['owing']] for r in rows]
                totals = ['Total', '', ''] + [sum((r[k] for r in rows), Decimal('0')) for k in keys] + [total]
                return download(fmt, 'debtors-ageing', 'Debtors ageing', headers, table,
                                subtitle=f'{len(rows)} student(s) owing', totals=totals, right_cols=list(range(3, 9)))
            headers = ['Student', 'Admission no', 'Class', 'Guardian phone', 'Billed', 'Paid', 'Owing']
            table = [[r['student'], r['admission_no'], r['class_name'], r['phone'], r['billed'] - r['discount'],
                      r['paid'], r['owing']] for r in rows]
            totals = ['Total', '', '', '', sum((r[4] for r in table), Decimal('0')),
                      sum((r[5] for r in table), Decimal('0')), total]
            return download(fmt, 'debtors', 'Debtors list', headers, table,
                            subtitle=f'{len(rows)} student(s) owing', totals=totals, right_cols=[4, 5, 6])
        ageing = {k: sum((r[k] for r in rows), Decimal('0')) for k in ('not_due', 'd0_30', 'd31_60', 'd61_90', 'd90_plus')}
        return Response({'count': len(rows), 'total': total, 'rows': rows, 'ageing': ageing})


def statement_lines(student):
    """Every charge, discount and payment for a student, oldest first, with a running balance."""
    lines = []
    for inv in Invoice.objects.filter(student=student).exclude(status='cancelled').select_related('term__academic_year'):
        lines.append({'date': inv.issue_date, 'kind': 'bill', 'ref': inv.number,
                      'description': f'Bill · {inv.term}', 'debit': inv.total_amount, 'credit': Decimal('0'),
                      'invoice': inv.id})
        if inv.discount_amount:
            lines.append({'date': inv.issue_date, 'kind': 'discount', 'ref': inv.number,
                          'description': 'Scholarship / discount', 'debit': Decimal('0'),
                          'credit': inv.discount_amount, 'invoice': inv.id})
    for p in Payment.objects.filter(invoice__student=student, status='completed').select_related('invoice'):
        lines.append({'date': timezone.localtime(p.paid_at).date(), 'kind': 'payment', 'ref': p.receipt_no or p.reference or p.invoice.number,
                      'description': f'Payment · {p.get_method_display()}', 'debit': Decimal('0'),
                      'credit': p.amount, 'invoice': p.invoice_id, 'payment': p.id})
    from billing.models import Refund
    for r in Refund.objects.filter(payment__invoice__student=student).select_related('payment'):
        lines.append({'date': timezone.localtime(r.refunded_at).date(), 'kind': 'refund', 'ref': r.payment.receipt_no,
                      'description': f'Refund · {r.get_method_display()} · {r.reason}', 'debit': r.amount,
                      'credit': Decimal('0'), 'invoice': r.payment.invoice_id, 'payment': r.payment_id})
    order = {'bill': 0, 'discount': 1, 'payment': 2, 'refund': 3}
    lines.sort(key=lambda r: (r['date'], order[r['kind']]))
    bal = Decimal('0')
    for r in lines:
        bal += r['debit'] - r['credit']
        r['balance'] = bal
    return lines, bal


class StudentStatementView(APIView):
    """GET /students/<id>/statement/  → account history; ?file=pdf|xlsx to download."""
    permission_classes = [CanSeeFees]

    def get(self, request, pk):
        student = Student.objects.select_related('school_class').filter(pk=pk).first()
        if not student:
            return Response({'detail': 'Student not found.'}, status=404)
        lines, balance = statement_lines(student)
        billed = sum((r['debit'] for r in lines if r['kind'] == 'bill'), Decimal('0'))
        paid = sum((r['credit'] for r in lines if r['kind'] == 'payment'), Decimal('0')) - \
            sum((r['debit'] for r in lines if r['kind'] == 'refund'), Decimal('0'))
        discounts = sum((r['credit'] for r in lines if r['kind'] == 'discount'), Decimal('0'))
        fmt = request.query_params.get('file')
        if fmt:
            headers = ['Date', 'Reference', 'Description', 'Charge', 'Paid / credit', 'Balance']
            table = [[r['date'].isoformat(), r['ref'], r['description'], r['debit'] or '', r['credit'] or '', r['balance']]
                     for r in lines]
            cls = student.school_class.name if student.school_class_id else 'No class'
            return download(fmt, f'statement-{student.admission_no}', f'Fee statement — {student.full_name}',
                            headers, table, subtitle=f'{student.admission_no} · {cls}',
                            totals=['Total', '', '', billed, paid + discounts, balance], right_cols=[3, 4, 5])
        active = [{'name': d.name, 'kind': d.kind, 'value': d.value, 'term': str(d.term) if d.term else 'All terms'}
                  for d in FeeDiscount.objects.filter(student=student, is_active=True).select_related('term')]
        return Response({
            'student': {'id': student.id, 'full_name': student.full_name, 'admission_no': student.admission_no,
                        'class_name': student.school_class.name if student.school_class_id else ''},
            'lines': lines, 'billed': billed, 'paid': paid, 'discounts': discounts, 'balance': balance,
            'scholarships': active, 'credit': student_credit(student.id),
        })
