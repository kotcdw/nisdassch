"""Integration registry, payload builders and submission runners.

Live HTTP delivery is used when an integration has a base_url and api_key;
otherwise submissions run in sandbox/simulation mode and are recorded with a
`sandbox-` reference so the workflow can be tested safely.
"""
import csv
import io
from datetime import date
from decimal import Decimal, InvalidOperation

import requests
from django.conf import settings
from django.utils import timezone

from integrations.models import BankStatementImport, BankStatementLine, Integration, IntegrationSubmission

INTEGRATION_DEFS = [
    {
        'key': 'ges', 'name': 'GES enrolment return',
        'description': 'Submit the termly enrolment return (boys, girls, total by class) to the Ghana Education Service portal.',
        'env': {'base_url': 'GES_API_URL', 'api_key': 'GES_API_KEY', 'client_id': 'GES_CLIENT_ID', 'client_secret': 'GES_CLIENT_SECRET'},
    },
    {
        'key': 'waec', 'name': 'WAEC candidates',
        'description': 'Submit BECE/WASSCE candidate lists to WAEC for index-number generation.',
        'env': {'base_url': 'WAEC_API_URL', 'api_key': 'WAEC_API_KEY', 'client_id': 'WAEC_CLIENT_ID', 'client_secret': 'WAEC_CLIENT_SECRET'},
    },
    {
        'key': 'gra', 'name': 'GRA PAYE return',
        'description': 'Submit monthly PAYE returns to the Ghana Revenue Authority.',
        'env': {'base_url': 'GRA_API_URL', 'api_key': 'GRA_API_KEY', 'client_id': 'GRA_CLIENT_ID', 'client_secret': 'GRA_CLIENT_SECRET'},
    },
    {
        'key': 'ssnit', 'name': 'SSNIT contributions',
        'description': 'Submit monthly SSNIT Tier 1 contribution schedules.',
        'env': {'base_url': 'SSNIT_API_URL', 'api_key': 'SSNIT_API_KEY', 'client_id': 'SSNIT_CLIENT_ID', 'client_secret': 'SSNIT_CLIENT_SECRET'},
    },
    {
        'key': 'bank', 'name': 'Bank reconciliation',
        'description': 'Generate bank credit files and import bank statements to reconcile payments.',
        'env': {'base_url': 'BANK_API_URL', 'api_key': 'BANK_API_KEY', 'client_id': 'BANK_CLIENT_ID', 'client_secret': 'BANK_CLIENT_SECRET'},
    },
]


def ensure_integrations():
    """Create integration rows from env on first use; keep user edits afterwards."""
    for spec in INTEGRATION_DEFS:
        env = spec['env']
        defaults = {
            'name': spec['name'], 'description': spec['description'],
            'base_url': getattr(settings, env['base_url'], '') if hasattr(settings, env['base_url']) else '',
        }
        obj, created = Integration.objects.get_or_create(key=spec['key'], defaults=defaults)
        if created:
            obj.api_key = getattr(settings, env['api_key'], '') if hasattr(settings, env['api_key']) else ''
            obj.client_id = getattr(settings, env['client_id'], '') if hasattr(settings, env['client_id']) else ''
            obj.client_secret = getattr(settings, env['client_secret'], '') if hasattr(settings, env['client_secret']) else ''
            obj.enabled = bool(obj.base_url)
            obj.save()
    return {i.key: i for i in Integration.objects.all()}


def _current_term():
    from schoolsettings.models import Term
    return Term.objects.filter(is_current=True).select_related('academic_year').first()


def _campus_filter(request):
    from api.scoping import request_campus_id
    return request_campus_id(request)


def build_payload(key, request, data=None):
    """Return payload + human reference for the integration."""
    from billing.models import Invoice
    from exams.models import Score
    from hr.models import Payslip, StaffProfile
    from schoolsettings.models import SchoolClass, SchoolProfile
    from students.models import Student

    data = data or {}
    campus_id = _campus_filter(request)
    school = SchoolProfile.objects.first()
    school_name = school.name if school else 'Naylor International S.D.A School'

    if key == 'ges':
        term = _current_term()
        classes = SchoolClass.objects.filter(is_active=True).select_related('program')
        if campus_id:
            classes = classes.filter(campus_id=campus_id)
        rows = []
        for c in classes.order_by('order', 'name'):
            students = c.students.all()
            if campus_id:
                students = students.filter(campus_id=campus_id) if students.filter(campus_id__isnull=False).exists() else c.students.all()
            boys = students.filter(gender='M').count()
            girls = students.filter(gender='F').count()
            rows.append({'class': c.name, 'program': c.program.name, 'boys': boys, 'girls': girls, 'total': boys + girls})
        payload = {
            'school': school_name, 'report': 'GES enrolment return',
            'term': f'{term.get_name_display()} {term.academic_year.name}' if term else '',
            'generated_at': timezone.now().isoformat(),
            'classes': rows,
            'totals': {'boys': sum(r['boys'] for r in rows), 'girls': sum(r['girls'] for r in rows), 'total': sum(r['total'] for r in rows)},
        }
        return payload, f'GES-{date.today():%Y%m%d}'

    if key == 'waec':
        cls_name = data.get('class_name') or 'JHS 3'
        students = Student.objects.filter(school_class__name__icontains=cls_name, is_active=True).select_related('school_class')
        if campus_id:
            students = students.filter(campus_id=campus_id)
        rows = [{
            'admission_no': s.admission_no, 'full_name': s.full_name, 'gender': s.gender,
            'class': s.school_class.name if s.school_class else '',
            'date_of_birth': s.date_of_birth.isoformat() if s.date_of_birth else None,
        } for s in students.order_by('full_name')]
        payload = {'school': school_name, 'exam': data.get('exam_name') or 'BECE', 'class': cls_name,
                   'generated_at': timezone.now().isoformat(), 'candidates': rows}
        return payload, f'WAEC-{date.today():%Y%m%d}'

    if key in ('gra', 'ssnit'):
        period = data.get('period')  # YYYY-MM
        slips = Payslip.objects.select_related('run', 'staff__user')
        if period and '-' in period:
            year, month = period.split('-')[:2]
            if year.isdigit() and month.isdigit():
                slips = slips.filter(run__year=int(year), run__month=int(month))
        else:
            latest = slips.order_by('-run__year', '-run__month').first()
            if latest:
                slips = slips.filter(run=latest.run)
        rows = []
        for p in slips:
            sp = p.staff
            if campus_id and sp.campus_id and str(sp.campus_id) != str(campus_id):
                continue
            rows.append({
                'staff_no': sp.staff_no, 'full_name': sp.user.full_name,
                'ssnit_number': sp.ssnit_number, 'tin_number': sp.tin_number,
                'gross': str(p.gross), 'ssnit': str(p.ssnit), 'paye': str(p.paye),
                'net': str(p.net), 'period': f'{p.run.year}-{p.run.month:02d}',
            })
        label = 'GRA PAYE return' if key == 'gra' else 'SSNIT contribution schedule'
        payload = {'school': school_name, 'return': label, 'period': period or (rows[0]['period'] if rows else ''),
                   'generated_at': timezone.now().isoformat(), 'employees': rows,
                   'totals': {
                       'gross': str(sum((Decimal(r['gross']) for r in rows), Decimal('0'))),
                       'ssnit': str(sum((Decimal(r['ssnit']) for r in rows), Decimal('0'))),
                       'paye': str(sum((Decimal(r['paye']) for r in rows), Decimal('0'))),
                   }}
        return payload, f'{key.upper()}-{(payload["period"] or date.today().strftime("%Y%m"))}'

    if key == 'bank':
        # Bank credit file from active staff net pay (latest payslip run)
        latest = Payslip.objects.select_related('run').order_by('-run__year', '-run__month').first()
        rows = []
        if latest:
            for p in Payslip.objects.filter(run=latest.run).select_related('staff__user'):
                sp = p.staff
                if campus_id and sp.campus_id and str(sp.campus_id) != str(campus_id):
                    continue
                rows.append({'staff_no': sp.staff_no, 'name': sp.user.full_name, 'bank': sp.bank_name,
                             'account': sp.bank_account, 'amount': str(p.net), 'period': f'{p.run.year}-{p.run.month:02d}'})
        payload = {'school': school_name, 'purpose': 'bank credit file', 'generated_at': timezone.now().isoformat(), 'beneficiaries': rows}
        return payload, f'BANK-{date.today():%Y%m%d}'

    payload = {'generated_at': timezone.now().isoformat(), 'data': data}
    return payload, f'INT-{key}-{date.today():%Y%m%d}'


def test_connection(integration):
    now = timezone.now()
    if not integration.base_url:
        integration.last_test_at = now
        integration.last_test_ok = None
        integration.last_test_message = 'No base URL configured — sandbox mode.'
        integration.save(update_fields=['last_test_at', 'last_test_ok', 'last_test_message', 'updated_at'])
        return {'ok': True, 'sandbox': True, 'message': integration.last_test_message}
    try:
        headers = {'Authorization': f'Bearer {integration.api_key}'} if integration.api_key else {}
        res = requests.get(integration.base_url, headers=headers, timeout=12)
        ok = 200 <= res.status_code < 400
        integration.last_test_ok = ok
        integration.last_test_message = f'HTTP {res.status_code}'
        integration.last_test_at = now
        integration.save(update_fields=['last_test_ok', 'last_test_message', 'last_test_at', 'updated_at'])
        return {'ok': ok, 'sandbox': False, 'message': integration.last_test_message}
    except Exception as exc:
        integration.last_test_ok = False
        integration.last_test_message = str(exc)[:300]
        integration.last_test_at = now
        integration.save(update_fields=['last_test_ok', 'last_test_message', 'last_test_at', 'updated_at'])
        return {'ok': False, 'sandbox': False, 'message': integration.last_test_message}


def submit(integration, payload, reference, user=None):
    submission = IntegrationSubmission.objects.create(
        integration=integration, reference=reference[:80], payload=payload, created_by=user,
    )
    live = bool(integration.enabled and integration.base_url and integration.api_key and integration.mode == 'live')
    if not live:
        submission.status = IntegrationSubmission.Status.SIMULATED
        submission.response = {'mode': 'sandbox', 'accepted': True, 'reference': reference}
        submission.completed_at = timezone.now()
        submission.attempts = 1
        submission.save()
        return submission
    headers = {'Content-Type': 'application/json'}
    if integration.api_key:
        headers['Authorization'] = f'Bearer {integration.api_key}'
    try:
        res = requests.post(integration.base_url, json=payload, headers=headers, timeout=20)
        submission.attempts += 1
        try:
            body = res.json()
        except ValueError:
            body = {'raw': res.text[:1000]}
        submission.response = body
        if 200 <= res.status_code < 300:
            submission.status = IntegrationSubmission.Status.SENT
        else:
            submission.status = IntegrationSubmission.Status.FAILED
            submission.error = f'HTTP {res.status_code}'
    except Exception as exc:
        submission.attempts += 1
        submission.status = IntegrationSubmission.Status.FAILED
        submission.error = str(exc)[:400]
    submission.completed_at = timezone.now()
    submission.save()
    return submission


def import_bank_statement(bank_name, filename, content, user=None):
    from billing.models import Invoice, Payment

    import_ = BankStatementImport.objects.create(bank_name=bank_name[:120], filename=(filename or '')[:200], imported_by=user)
    lines = list(csv.DictReader(io.StringIO(content)))
    matched = 0
    for i, raw in enumerate(lines, start=1):
        row = {(k or '').strip().lower(): (v or '').strip() for k, v in raw.items()}
        ref = row.get('reference') or row.get('ref') or row.get('narration') or ''
        amt_raw = row.get('amount') or row.get('credit') or '0'
        try:
            amount = Decimal(amt_raw.replace(',', '').replace('GHS', '').strip() or '0')
        except InvalidOperation:
            amount = Decimal('0')
        payment = None
        invoice = None
        if ref:
            invoice = Invoice.objects.filter(number__iexact=ref).first()
            if invoice is None:
                invoice = Invoice.objects.filter(number__icontains=ref).first()
            if invoice is not None:
                payment = Payment.objects.filter(invoice=invoice, amount=amount, status='completed').first()
            if payment is None and invoice is None:
                payment = Payment.objects.filter(reference__iexact=ref, amount=amount).first()
                if payment:
                    invoice = payment.invoice
        line = BankStatementLine.objects.create(
            statement=import_, line_no=i, date=row.get('date', '')[:40], reference=ref[:120],
            narration=(row.get('narration') or row.get('description') or '')[:240], amount=amount,
            matched_payment=payment, matched_invoice=invoice,
        )
        if payment or invoice:
            matched += 1
    import_.rows_total = len(lines)
    import_.rows_matched = matched
    import_.rows_unmatched = len(lines) - matched
    import_.save(update_fields=['rows_total', 'rows_matched', 'rows_unmatched'])
    return import_
