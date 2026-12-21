"""Bulk student import from CSV or Excel: template, preview (dry_run) and commit.

GET  /import/students/            -> the CSV template (headers, two example rows)
GET  /import/students/?columns=1  -> the columns and what goes in each
POST /import/students/ dry_run=1  -> every row checked, nothing written
POST /import/students/            -> valid rows created (with their guardian); bad rows reported
"""
import csv
import io
import re
from datetime import datetime

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from api.permissions import IsSchoolAdmin
from students.models import Student, Guardian
from schoolsettings.models import SchoolClass

# (column, also accepted as, what goes in it). The first ones are what most schools fill.
COLUMNS = [
    ('full_name', ('name', 'student_name'), 'Required. First, middle and last name.'),
    ('gender', ('sex',), 'Required. M or F (Male / Female also accepted).'),
    ('class', ('class_name',), 'Class name exactly as in School settings, e.g. Basic 4.'),
    ('date_of_birth', ('dob',), 'YYYY-MM-DD or DD/MM/YYYY.'),
    ('admission_no', ('admission_number', 'admission'), 'Leave blank to get the next number.'),
    ('admission_date', (), 'YYYY-MM-DD or DD/MM/YYYY. Blank means today.'),
    ('stage', (), 'enrolled (the default), admitted, applied or enquiry.'),
    ('guardian_name', ('parent_name',), 'Primary guardian.'),
    ('guardian_relationship', ('relationship',), 'mother, father, guardian or other.'),
    ('guardian_phone', ('parent_phone', 'phone'), 'e.g. 0241234567.'),
    ('guardian_email', ('parent_email', 'email'), ''),
    ('blood_group', (), 'e.g. O+.'),
    ('allergies', (), ''),
    ('medical_conditions', (), ''),
    ('home_address', ('address',), ''),
    ('hometown', (), ''),
    ('region', (), 'e.g. Ashanti.'),
    ('nationality', (), 'Blank means Ghanaian.'),
    ('religion', (), ''),
    ('previous_school', (), ''),
    ('ghana_card_no', (), 'GHA-123456789-0.'),
    ('nhis_no', (), ''),
    ('fee_category', (), 'Blank means Standard.'),
    ('notes', (), ''),
]
TEXT_LIMITS = {'blood_group': 4, 'allergies': 240, 'medical_conditions': 240, 'home_address': 240,
               'hometown': 80, 'region': 40, 'nationality': 60, 'religion': 60, 'previous_school': 160,
               'nhis_no': 24, 'fee_category': 24}
STAGES = ('enrolled', 'admitted', 'applied', 'enquiry')
RELATIONS = ('mother', 'father', 'guardian', 'other')
MAX_ROWS = 2000


def _normalise(value):
    return '' if value is None else str(value).strip()


def _is_date(value):
    return hasattr(value, 'year') and hasattr(value, 'month')


def _key(header):
    return re.sub(r'[\s\-]+', '_', _normalise(header).lower().replace('.', ''))


def _parse_date(value):
    if _is_date(value):                       # a date cell from Excel
        return value.date() if hasattr(value, 'date') else value
    value = _normalise(value)
    if not value:
        return None
    value = value.split(' ')[0]
    for fmt in ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%m/%d/%Y'):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def _next_admission_no():
    year = timezone.localdate().year
    prefix = f'NIS/{year}/'
    highest = 0
    for number in Student.objects.filter(admission_no__startswith=prefix).values_list('admission_no', flat=True):
        tail = number[len(prefix):]
        if tail.isdigit():
            highest = max(highest, int(tail))
    seq = highest + 1
    while Student.objects.filter(admission_no=f'{prefix}{seq:04d}').exists():
        seq += 1
    return f'{prefix}{seq:04d}'


def _filled(v):
    return _is_date(v) or _normalise(v) != ''


def _canon(raw):
    """Map whatever headers the file used onto our column names."""
    out = {_key(k): v for k, v in raw.items() if k is not None}
    for col, aliases, _help in COLUMNS:
        if not _filled(out.get(col)):
            for a in aliases:
                if _filled(out.get(a)):
                    out[col] = out[a]
                    break
    return out


def _read_upload(upload):
    name = (upload.name or '').lower()
    data = upload.read()
    if name.endswith(('.xlsx', '.xlsm')):
        from openpyxl import load_workbook
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:
            raise ValueError('That Excel file could not be opened. Save it again as .xlsx or as CSV.')
        it = wb.worksheets[0].iter_rows(values_only=True)
        headers = next(it, None)
        if not headers:
            return []
        rows = []
        for values in it:
            if values is None or all(v in (None, '') for v in values):
                continue
            rows.append({str(h or ''): v for h, v in zip(headers, values)})
        return rows
    if name and not name.endswith(('.csv', '.txt')):
        raise ValueError('Upload a CSV file (.csv) or an Excel workbook (.xlsx).')
    try:
        content = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        content = data.decode('latin-1', errors='replace')
    try:
        dialect = csv.Sniffer().sniff(content[:2048], delimiters=',;\t')
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(content), dialect=dialect)
    return [r for r in reader if any(_normalise(v) for k, v in r.items() if k is not None)]


def template_csv():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow([c for c, _a, _h in COLUMNS])
    names = list(SchoolClass.objects.order_by('name').values_list('name', flat=True)[:2]) or ['Basic 1', 'Basic 2']
    names = (names * 2)[:2]
    sample = [
        {'full_name': 'Ama Serwaa Mensah', 'gender': 'F', 'class': names[0], 'date_of_birth': '2016-03-14',
         'stage': 'enrolled', 'guardian_name': 'Akosua Mensah', 'guardian_relationship': 'mother',
         'guardian_phone': '0241234567', 'region': 'Ashanti', 'nationality': 'Ghanaian'},
        {'full_name': 'Kofi Boateng', 'gender': 'M', 'class': names[1], 'date_of_birth': '15/08/2015',
         'guardian_name': 'Kwame Boateng', 'guardian_relationship': 'father', 'guardian_phone': '0201234567',
         'allergies': 'Groundnuts'},
    ]
    for s in sample:
        w.writerow([s.get(c, '') for c, _a, _h in COLUMNS])
    return '\ufeff' + out.getvalue()


class StudentImportView(APIView):
    """GET the template; POST a CSV/Excel file (field `file`) or JSON {rows:[...]}, with dry_run to check only."""
    permission_classes = [IsSchoolAdmin]

    def get(self, request):
        if request.query_params.get('columns'):
            return Response({'columns': [{'key': c, 'also': list(a), 'help': h} for c, a, h in COLUMNS],
                             'max_rows': MAX_ROWS})
        resp = HttpResponse(template_csv(), content_type='text/csv; charset=utf-8')
        resp['Content-Disposition'] = 'attachment; filename="student-import-template.csv"'
        return resp

    def post(self, request):
        dry_run = str(request.data.get('dry_run', '')).lower() in ('1', 'true', 'yes')
        raw_rows = []
        upload = request.FILES.get('file')
        if upload:
            if upload.size > 5 * 1024 * 1024:
                return Response({'detail': 'That file is larger than 5 MB. Split it into smaller files.'}, status=400)
            try:
                raw_rows = _read_upload(upload)
            except ValueError as e:
                return Response({'detail': str(e)}, status=400)
        else:
            rows = request.data.get('rows') if isinstance(request.data, dict) else None
            if isinstance(rows, list):
                raw_rows = [r for r in rows if isinstance(r, dict)]
        if not raw_rows:
            return Response({'detail': 'No pupils were found. Check that the first row holds the column names.'}, status=400)
        if len(raw_rows) > MAX_ROWS:
            return Response({'detail': f'Import at most {MAX_ROWS} rows at a time.'}, status=400)

        first = _canon(raw_rows[0])
        if 'full_name' not in first:
            return Response({'detail': 'The file has no full_name (or name) column. Download the template '
                                       'and copy your pupils into it.'}, status=400)
        known = {c for c, _a, _h in COLUMNS} | {a for _c, al, _h in COLUMNS for a in al}
        ignored = sorted(k for k in first if k and k not in known)

        classes = {' '.join(c.name.lower().split()): c for c in SchoolClass.objects.all()}
        existing = {a.upper() for a in Student.objects.values_list('admission_no', flat=True)}
        on_file = {}
        for name, dob, cls_id in Student.objects.values_list('full_name', 'date_of_birth', 'school_class_id'):
            on_file.setdefault(' '.join(name.lower().split()), []).append((dob, cls_id))
        seen_adm, seen_names = set(), {}
        prepared, errors, preview = [], [], []
        this_year = timezone.localdate().year
        for index, raw0 in enumerate(raw_rows, start=2):
            raw = _canon(raw0)
            row_errors, warnings = [], []
            full_name = ' '.join(_normalise(raw.get('full_name')).split())
            admission = _normalise(raw.get('admission_no')).upper()
            g = _normalise(raw.get('gender')).upper()
            gender = {'MALE': 'M', 'FEMALE': 'F', 'BOY': 'M', 'GIRL': 'F'}.get(g, g)
            class_text = ' '.join(_normalise(raw.get('class')).split())
            dob = _parse_date(raw.get('date_of_birth'))
            admission_date = _parse_date(raw.get('admission_date'))
            stage = _normalise(raw.get('stage')).lower() or 'enrolled'
            gname = ' '.join(_normalise(raw.get('guardian_name')).split())
            grel = _normalise(raw.get('guardian_relationship')).lower() or 'guardian'
            gphone = re.sub(r'[\s\-().]', '', _normalise(raw.get('guardian_phone')))
            if re.fullmatch(r'\d{9}', gphone):          # Excel drops the leading 0
                gphone = '0' + gphone
            gemail = _normalise(raw.get('guardian_email'))
            card = _normalise(raw.get('ghana_card_no')).upper()

            if len(full_name) < 2:
                row_errors.append('Full name is missing.')
            if gender not in ('M', 'F'):
                row_errors.append('Gender must be M or F.' if g else 'Gender is missing (M or F).')
            if admission and admission in existing:
                row_errors.append(f'Admission number {admission} is already used.')
            if admission and admission in seen_adm:
                row_errors.append(f'Admission number {admission} appears twice in this file.')
            cls = classes.get(class_text.lower()) if class_text else None
            if class_text and not cls:
                row_errors.append(f'Class "{class_text}" is not set up in School settings.')
            if not class_text:
                warnings.append('No class given: the pupil is added without one.')
            if _filled(raw.get('date_of_birth')) and not dob:
                row_errors.append('Date of birth must be YYYY-MM-DD or DD/MM/YYYY.')
            elif dob and not (this_year - 30 <= dob.year <= this_year):
                row_errors.append('Date of birth is not a believable pupil age.')
            if _filled(raw.get('admission_date')) and not admission_date:
                row_errors.append('Admission date must be YYYY-MM-DD or DD/MM/YYYY.')
            if stage not in STAGES:
                row_errors.append('Stage must be enrolled, admitted, applied or enquiry.')
            if grel not in RELATIONS:
                row_errors.append('Guardian relationship must be mother, father, guardian or other.')
            if gphone and not re.fullmatch(r'\+?\d{9,15}', gphone):
                row_errors.append('Guardian phone should be digits only, e.g. 0241234567.')
            if gemail and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', gemail):
                row_errors.append('Guardian email does not look right.')
            if (gphone or gemail) and not gname:
                row_errors.append('Guardian phone or email given without a guardian name.')
            if card and not re.fullmatch(r'GHA-\d{9}-\d', card):
                row_errors.append('Ghana Card number should look like GHA-123456789-0.')
            if full_name and not gname:
                warnings.append('No guardian: add one later so SMS and the parent portal work.')
            key = full_name.lower()
            for odob, ocls in on_file.get(key, []):
                if (dob and odob == dob) or (cls and ocls == cls.id) or not dob or not odob:
                    warnings.append('A pupil with this name is already on file; check this is not a duplicate.')
                    break
            if key and key in seen_names:
                warnings.append(f'Same name as line {seen_names[key]} in this file.')
            if key:
                seen_names.setdefault(key, index)
            for field, limit in TEXT_LIMITS.items():
                if len(_normalise(raw.get(field))) > limit:
                    warnings.append(f'{field.replace("_", " ").capitalize()} is cut to {limit} characters.')
            if admission:
                seen_adm.add(admission)

            preview.append({
                'line': index, 'admission_no': admission, 'full_name': full_name, 'gender': gender,
                'class_name': cls.name if cls else class_text,
                'date_of_birth': dob.isoformat() if dob else '', 'stage': stage,
                'guardian': gname, 'guardian_phone': gphone,
                'errors': row_errors, 'warnings': warnings,
            })
            if row_errors:
                errors.append({'line': index, 'full_name': full_name, 'errors': row_errors})
                continue
            item = {
                'admission_no': admission, 'full_name': full_name, 'gender': gender,
                'school_class': cls, 'date_of_birth': dob, 'admission_date': admission_date, 'stage': stage,
                'ghana_card_no': card, 'notes': _normalise(raw.get('notes')),
                'guardian': {'name': gname, 'relationship': grel, 'phone': gphone, 'email': gemail} if gname else None,
            }
            for field, limit in TEXT_LIMITS.items():
                item[field] = _normalise(raw.get(field))[:limit]
            item['nationality'] = item['nationality'] or 'Ghanaian'
            item['fee_category'] = item['fee_category'] or 'Standard'
            prepared.append(item)

        summary = {'total': len(raw_rows), 'valid': len(prepared), 'invalid': len(errors),
                   'with_warnings': sum(1 for p in preview if p['warnings'] and not p['errors']),
                   'ignored_columns': ignored}
        if dry_run:
            return Response({'ok': True, 'dry_run': True, **summary, 'errors': errors, 'preview': preview})

        created = []
        with transaction.atomic():
            for item in prepared:
                guardian = item.pop('guardian')
                admission_no = item.pop('admission_no') or _next_admission_no()
                while Student.objects.filter(admission_no=admission_no).exists():
                    admission_no = _next_admission_no()
                if not item['date_of_birth']:
                    item.pop('date_of_birth')
                if not item['admission_date']:
                    item.pop('admission_date')
                cls = item.get('school_class')
                student = Student.objects.create(admission_no=admission_no, is_active=True,
                                                 campus_id=cls.campus_id if cls else None, **item)
                if guardian:
                    Guardian.objects.create(student=student, is_primary=True, **guardian)
                created.append({'id': student.id, 'admission_no': student.admission_no,
                                'full_name': student.full_name, 'class_name': cls.name if cls else ''})
        if created:
            from accounts.audit import log_audit
            log_audit(request.user, 'student.import',
                      f'Imported {len(created)} pupil(s); {len(errors)} row(s) skipped', entity='Student')
        return Response({'ok': True, 'dry_run': False, **summary, 'created': len(created), 'students': created,
                         'errors': errors}, status=status.HTTP_201_CREATED)
