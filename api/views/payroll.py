"""Payroll processing with Ghana SSNIT/PAYE deductions, payslip records,
printable payslips and payslip e-mail to staff.

SSNIT (National Pensions Act 766): 18.5% of basic salary in total —
5.5% from the employee, 13% from the employer. Of that 18.5%, 13.5% is
Tier 1 (paid to SSNIT) and 5% is Tier 2 (paid to the occupational
pension trustee). PAYE is charged on basic less the employee's 5.5%.
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.notifications import queue_email
from api.docx_story import document_response
from api.permissions import CanManageStaff
from api.serializers.hr import PayrollRunSerializer
from hr.models import PayrollRun, Payslip, StaffProfile

SSNIT_EMPLOYEE_RATE = Decimal('0.055')
SSNIT_EMPLOYER_RATE = Decimal('0.13')
SSNIT_TIER1_RATE = Decimal('0.135')
SSNIT_TIER2_RATE = Decimal('0.05')

# Monthly chargeable income bands (GHS) — configurable via settings if needed.
PAYE_BANDS = [
    (Decimal('490'), Decimal('0')),
    (Decimal('110'), Decimal('0.05')),
    (Decimal('130'), Decimal('0.10')),
    (Decimal('3166.67'), Decimal('0.175')),
    (Decimal('16000'), Decimal('0.25')),
    (Decimal('30520'), Decimal('0.30')),
    (None, Decimal('0.35')),
]


def _money(value):
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


def compute_payroll(gross):
    gross = _money(gross or 0)
    ssnit = _money(gross * SSNIT_EMPLOYEE_RATE)
    employer_ssnit = _money(gross * SSNIT_EMPLOYER_RATE)
    tier1 = _money(gross * SSNIT_TIER1_RATE)
    # Tier 2 takes whatever rounding is left so tier 1 + tier 2 always equals the 18.5% total.
    tier2 = ssnit + employer_ssnit - tier1
    taxable = max(Decimal('0'), gross - ssnit)
    remaining = taxable
    paye = Decimal('0')
    for band, rate in PAYE_BANDS:
        if remaining <= 0:
            break
        amount = remaining if band is None else min(remaining, band)
        paye += amount * rate
        remaining -= amount
    paye = paye.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    net = (gross - ssnit - paye).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)
    return {'gross': gross, 'ssnit': ssnit, 'taxable': taxable, 'paye': paye, 'net': net,
            'employer_ssnit': employer_ssnit, 'tier1': tier1, 'tier2': tier2}


class PayrollProcessView(APIView):
    permission_classes = [CanManageStaff]

    def post(self, request):
        try:
            month = int(request.data.get('month'))
            year = int(request.data.get('year'))
        except (TypeError, ValueError):
            return Response({'detail': 'Month and year are required.'}, status=400)
        if not 1 <= month <= 12 or not 2000 <= year <= 2100:
            return Response({'detail': 'Enter a valid month and year.'}, status=400)
        if PayrollRun.objects.filter(month=month, year=year).exists():
            return Response({'detail': 'Payroll for that month has already been processed.'}, status=400)
        staff = list(StaffProfile.objects.filter(status='active', monthly_salary__isnull=False)
                     .select_related('user').exclude(monthly_salary=0))
        if not staff:
            return Response({'detail': 'No active staff with a monthly salary.'}, status=400)

        rows = [compute_payroll(sp.monthly_salary) for sp in staff]
        totals = {k: sum((r[k] for r in rows), Decimal('0')) for k in ('gross', 'ssnit', 'paye', 'net', 'employer_ssnit')}
        with transaction.atomic():
            run = PayrollRun.objects.create(
                month=month, year=year, processed_by=request.user,
                total_gross=totals['gross'], total_ssnit=totals['ssnit'],
                total_paye=totals['paye'], total_net=totals['net'],
                total_employer_ssnit=totals['employer_ssnit'],
            )
            for sp, r in zip(staff, rows):
                Payslip.objects.create(run=run, staff=sp, gross=r['gross'], ssnit=r['ssnit'], paye=r['paye'], net=r['net'],
                                       employer_ssnit=r['employer_ssnit'], tier1=r['tier1'], tier2=r['tier2'])
        log_audit(request.user, 'payroll.processed',
                  f'Payroll processed for {year}-{month:02d}: {len(staff)} staff, gross GHS {totals["gross"]:,.2f}',
                  entity='payroll_run', object_id=run.id,
                  details={'month': month, 'year': year, 'staff': len(staff), 'net': str(totals['net'])})
        return Response({'ok': True, 'run': PayrollRunSerializer(run).data, 'payslips': len(rows)}, status=201)


def _pdf_response(content, filename):
    response = HttpResponse(content, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


def _slips(run):
    return run.payslips.select_related('run', 'staff__user', 'staff__department')


class PayslipPDFView(APIView):
    """GET → one payslip as a PDF. HR/admin can open any; a staff member only their own."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, pk):
        from api.pdf import payslips_pdf
        slip = Payslip.objects.select_related('run', 'staff__user', 'staff__department').filter(pk=pk).first()
        if not slip:
            return Response({'detail': 'Payslip not found.'}, status=404)
        if not (request.user.can_manage_staff() or slip.staff.user_id == request.user.id):
            return Response({'detail': 'You do not have permission to open this payslip.'}, status=403)
        name = slip.staff.staff_no or slip.staff_id
        return document_response(request, lambda: payslips_pdf([slip]), f'payslip-{slip.run.year}-{slip.run.month:02d}-{name}')


class MyPayslipsView(APIView):
    """GET → the signed-in staff member's own payslips, newest first."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        from api.serializers.hr import PayslipSerializer
        slips = Payslip.objects.select_related('run', 'staff__user').filter(staff__user=request.user).order_by('-run__year', '-run__month')
        return Response(PayslipSerializer(slips, many=True).data)


class PayrollRunPayslipsPDFView(APIView):
    """GET → every payslip of a payroll run in one PDF, one page each, for printing."""
    permission_classes = [CanManageStaff]

    def get(self, request, pk):
        from api.pdf import payslips_pdf
        run = PayrollRun.objects.filter(pk=pk).first()
        if not run:
            return Response({'detail': 'Payroll run not found.'}, status=404)
        slips = list(_slips(run))
        if not slips:
            return Response({'detail': 'This payroll run has no payslips.'}, status=400)
        return document_response(request, lambda: payslips_pdf(slips), f'payslips-{run.year}-{run.month:02d}')


class PayrollRunEmailView(APIView):
    """POST → e-mail each staff member their own payslip PDF. Staff without an
    e-mail address are skipped and counted."""
    permission_classes = [CanManageStaff]

    def post(self, request, pk):
        from api.pdf import payslips_pdf
        run = PayrollRun.objects.filter(pk=pk).first()
        if not run:
            return Response({'detail': 'Payroll run not found.'}, status=404)
        period = timezone.datetime(run.year, run.month, 1).strftime('%B %Y')
        queued, skipped = 0, []
        for slip in _slips(run):
            email = (slip.staff.user.email or '').strip()
            if not email:
                skipped.append(slip.staff.user.full_name)
                continue
            body = (f'Dear {slip.staff.user.full_name},\n\nPlease find attached your payslip for {period}.\n'
                    f'Net pay: GHS {slip.net:,.2f}.\n\nRegards,\nAccounts Office')
            queue_email(email, f'Payslip for {period}', body, kind='payslip',
                        attachments=[(f'payslip-{run.year}-{run.month:02d}.pdf', payslips_pdf([slip]), 'application/pdf')])
            slip.emailed_at = timezone.now()
            slip.save(update_fields=['emailed_at'])
            queued += 1
        log_audit(request.user, 'payroll.payslips.emailed',
                  f'Payslips for {period} queued for {queued} staff ({len(skipped)} without e-mail)',
                  entity='payroll_run', object_id=run.id, details={'queued': queued, 'skipped': skipped})
        return Response({'ok': True, 'queued': queued, 'skipped': skipped})
