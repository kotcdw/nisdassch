"""Bringing records in from files, and keeping a pupil's papers.

Two separate jobs that share one reader (``api.extract``):

* **Import** — read a spreadsheet, document, PDF or photograph, guess
  which column is which, and hand the rows back for checking. Nothing
  is written until the corrected rows come back to ``commit``.
* **Documents** — attach a file to a pupil's record and keep it.
"""
import re
from datetime import datetime

from django.db import transaction
from django.http import FileResponse, Http404
from django.utils import timezone
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.audit import log_audit
from api.extract import IMAGE_EXT, capabilities, extract
from api.permissions import IsSchoolAdmin, StudentPermission
from schoolsettings.models import SchoolClass
from students.models import Guardian, Student, StudentDocument


# ───────────────────────────── Column guessing ─────────────────────────────
# What the school's own spreadsheets tend to call each thing. Matching is
# loose on purpose: punctuation and case are stripped before comparing.
FIELDS = [
    ('full_name',      'Full name',        ['fullname', 'name', 'studentname', 'pupilname', 'names', 'nameofstudent', 'nameofpupil', 'surnameandothernames']),
    ('admission_no',   'Admission number', ['admissionno', 'admissionnumber', 'admno', 'indexno', 'indexnumber', 'studentid', 'id']),
    ('gender',         'Gender',           ['gender', 'sex', 'mf', 'bg']),
    ('date_of_birth',  'Date of birth',    ['dateofbirth', 'dob', 'birthdate', 'born']),
    ('class_name',     'Class',            ['class', 'classname', 'grade', 'form', 'level', 'stream']),
    ('guardian_name',  'Guardian name',    ['guardian', 'guardianname', 'parent', 'parentname', 'fathersname', 'mothersname', 'parentguardian', 'nextofkin']),
    ('guardian_phone', 'Guardian phone',   ['phone', 'phoneno', 'telephone', 'mobile', 'contact', 'guardianphone', 'parentphone', 'contactnumber', 'tel']),
    ('guardian_email', 'Guardian email',   ['email', 'emailaddress', 'guardianemail', 'parentemail']),
    ('address',        'Address',          ['address', 'residence', 'hometown', 'location']),
]
FIELD_KEYS = [f[0] for f in FIELDS]
FIELD_LABELS = {f[0]: f[1] for f in FIELDS}


def _slug(text):
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def _guess_columns(header):
    """Map each column of the header row to a field key, or ''.

    Exact matches are settled first across every column, then the rest
    fall back to containment with the longest alias winning. Without
    that order "Guardian phone" matches the alias "guardian" and lands
    on the guardian's name.
    """
    out = [''] * len(header)
    slugs = [_slug(c) for c in header]
    taken = set()

    for col, s in enumerate(slugs):
        if not s:
            continue
        for key, _label, aliases in FIELDS:
            if key not in taken and s in aliases:
                out[col] = key
                taken.add(key)
                break

    for col, s in enumerate(slugs):
        if out[col] or not s or len(s) < 3:
            continue
        best, best_len = '', 0
        for key, _label, aliases in FIELDS:
            if key in taken:
                continue
            for a in aliases:
                if a and a in s and len(a) > best_len:
                    best, best_len = key, len(a)
        if best:
            out[col] = best
            taken.add(best)
    return out


def _looks_like_header(row):
    """A header row is words, not data: no dates, few digits."""
    if not row:
        return False
    hits = sum(1 for c in row if _guess_columns([c])[0])
    digits = sum(1 for c in row if re.fullmatch(r'[\d/\-. ]+', (c or '').strip() or 'x'))
    return hits >= 2 and digits <= len(row) // 3


# ───────────────────────────── Cleaning values ─────────────────────────────
DATE_FORMATS = ('%Y-%m-%d', '%d/%m/%Y', '%d-%m-%Y', '%m/%d/%Y', '%d/%m/%y',
                '%d %b %Y', '%d %B %Y', '%b %d %Y', '%B %d %Y', '%Y/%m/%d')


def _clean_date(value):
    v = (value or '').strip().replace(',', '')
    if not v:
        return '', None
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(v, fmt).date()
        except ValueError:
            continue
        if d > timezone.localdate():
            return '', 'That date of birth is in the future.'
        if d.year < 1950:
            return '', 'That date of birth looks wrong.'
        return d.isoformat(), None
    return '', f'“{value}” is not a date this can read.'


def _clean_gender(value):
    v = _slug(value)
    if v in ('m', 'male', 'boy', 'b'):
        return 'M', None
    if v in ('f', 'female', 'girl', 'g'):
        return 'F', None
    if not v:
        return '', None
    return '', f'“{value}” is not a gender this can read.'


def _clean_phone(value):
    """Ghana numbers, however they were typed."""
    v = re.sub(r'[^\d+]', '', value or '')
    if not v:
        return '', None
    if v.startswith('+233'):
        v = '0' + v[4:]
    elif v.startswith('233') and len(v) == 12:
        v = '0' + v[3:]
    if re.fullmatch(r'0\d{9}', v):
        return v, None
    return v, f'“{value}” is not a 10-digit Ghana number.'


def _clean_email(value):
    v = (value or '').strip()
    if not v:
        return '', None
    if re.fullmatch(r'[^@\s]+@[^@\s]+\.[A-Za-z]{2,}', v):
        return v.lower(), None
    return '', f'“{value}” is not an email address.'


def _clean_name(value):
    v = re.sub(r'\s+', ' ', (value or '').strip())
    # OCR tends to leave stray punctuation at the ends of a name.
    v = v.strip(' .,;:|_-')
    if not v:
        return '', 'A name is required.'
    if len(v) < 2:
        return v, 'That name looks too short.'
    if re.fullmatch(r'[\d\W]+', v):
        return '', f'“{value}” does not look like a name.'
    return v, None


CLEANERS = {
    'full_name': _clean_name,
    'guardian_name': lambda v: (re.sub(r'\s+', ' ', (v or '').strip(' .,;:|_-')), None),
    'date_of_birth': _clean_date,
    'gender': _clean_gender,
    'guardian_phone': _clean_phone,
    'guardian_email': _clean_email,
}


# What may be attached to a pupil's record. Anything that a browser
# could be talked into executing — .html, .svg, .js — stays out, and
# so does anything executable.
IMPORT_EXT = {'.csv', '.tsv', '.txt', '.xlsx', '.xlsm', '.docx', '.pdf'} | IMAGE_EXT

ALLOWED_DOC_EXT = {
    '.pdf', '.doc', '.docx', '.odt', '.rtf', '.txt',
    '.xls', '.xlsx', '.csv',
    '.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tif', '.tiff', '.heic',
}


def _check_upload(upload, allowed, limit_mb=25):
    """None if the file is acceptable, otherwise a sentence to show."""
    name = (upload.name or '').lower()
    ext = name[name.rfind('.'):] if '.' in name else ''
    if upload.size > limit_mb * 1024 * 1024:
        return f'That file is larger than {limit_mb} MB.'
    if not upload.size:
        return 'That file is empty.'
    if ext not in allowed:
        return (f'{ext or "That file type"} cannot be attached. '
                f'Use a PDF, a Word or Excel file, or a picture.')
    return None


class CanImport(BasePermission):
    message = 'You do not have access to bulk import.'

    def has_permission(self, request, view):
        u = request.user
        return bool(u and u.is_authenticated and u.can_access('import'))


class ImportCapabilitiesView(APIView):
    """What this server can read, and what is still missing."""
    permission_classes = [CanImport]

    def get(self, request):
        return Response({'readers': capabilities(), 'fields': [
            {'key': k, 'label': l} for k, l, _a in FIELDS]})


class ImportPreviewView(APIView):
    """Read an uploaded file and hand back rows to check. Writes nothing."""
    permission_classes = [CanImport]

    def post(self, request):
        upload = request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Choose a file to read.'}, status=400)
        problem = _check_upload(upload, IMPORT_EXT)
        if problem:
            return Response({'detail': problem}, status=400)
        try:
            parsed = extract(upload.name, upload.read())
        except ValueError as e:
            return Response({'detail': str(e)}, status=400)
        except Exception:
            return Response({'detail': 'That file could not be read. If it is a scan, '
                                       'upload it as a photograph instead.'}, status=400)

        table = max(parsed.get('tables') or [[]], key=len)
        if not table:
            return Response({'detail': 'No rows were found in that file.'}, status=400)

        width = max(len(r) for r in table)
        table = [list(r) + [''] * (width - len(r)) for r in table]
        confidence = parsed.get('confidence') or []

        header_row, body = [''] * width, table
        if _looks_like_header(table[0]):
            header_row, body = table[0], table[1:]
            confidence = confidence[1:] if confidence else []
        mapping = _guess_columns(header_row)
        if not any(mapping):
            # No usable header — guess from the shape of the data instead.
            mapping = _guess_from_body(body, width)

        rows = [self._row(i, cells, mapping, confidence[i] if i < len(confidence) else None)
                for i, cells in enumerate(body)]
        rows = [r for r in rows if any(v for v in r['values'].values())]

        known = {c.name.lower(): c.id for c in SchoolClass.objects.all()}
        for r in rows:
            name = (r['values'].get('class_name') or '').strip()
            if name and name.lower() not in known:
                r['issues'].setdefault('class_name', f'There is no class called “{name}”. '
                                                     'It will be left unset.')
        return Response({
            'kind': parsed.get('kind'), 'ocr': bool(parsed.get('ocr')),
            'header': header_row, 'mapping': mapping, 'columns': width,
            'rows': rows, 'row_count': len(rows),
            'fields': [{'key': k, 'label': l} for k, l, _a in FIELDS],
            'classes': [{'id': c.id, 'name': c.name} for c in SchoolClass.objects.all()],
            'filename': upload.name,
        })

    def _row(self, index, cells, mapping, conf):
        values, issues, raw = {}, {}, {}
        for col, key in enumerate(mapping):
            if not key or col >= len(cells):
                continue
            original = cells[col]
            raw[key] = original
            cleaner = CLEANERS.get(key)
            if cleaner:
                value, problem = cleaner(original)
                if problem:
                    issues[key] = problem
            else:
                value = (original or '').strip()
            values[key] = value
        if not (values.get('full_name') or '').strip():
            issues.setdefault('full_name', 'A name is required.')
        low = [i for i, c in enumerate(conf or []) if c < 70]
        return {'index': index, 'values': values, 'raw': raw, 'issues': issues,
                'low_confidence': [mapping[i] for i in low if i < len(mapping) and mapping[i]]}


def _guess_from_body(body, width):
    """No header: work out each column from what is in it."""
    mapping = [''] * width
    sample = body[:12]
    for col in range(width):
        vals = [(r[col] or '').strip() for r in sample if col < len(r) and (r[col] or '').strip()]
        if not vals:
            continue
        if all(_clean_gender(v)[0] for v in vals):
            mapping[col] = 'gender'
        elif all(_clean_date(v)[0] for v in vals):
            mapping[col] = 'date_of_birth'
        elif all(re.fullmatch(r'[\d +\-()]{9,15}', v) for v in vals):
            mapping[col] = 'guardian_phone'
        elif all('@' in v for v in vals):
            mapping[col] = 'guardian_email'
        elif all(re.search(r'\d', v) and '/' in v for v in vals):
            mapping[col] = 'admission_no'
    if 'full_name' not in mapping:
        # The widest column of words is almost always the name.
        best, score = None, 0
        for col in range(width):
            if mapping[col]:
                continue
            vals = [(r[col] or '').strip() for r in sample if col < len(r)]
            words = sum(len(v.split()) for v in vals if v)
            if words > score:
                best, score = col, words
        if best is not None:
            mapping[best] = 'full_name'
    return mapping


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


class ImportCommitView(APIView):
    """Save the rows the user has checked. All or nothing."""
    permission_classes = [IsSchoolAdmin]

    def post(self, request):
        rows = request.data.get('rows') or []
        if not rows:
            return Response({'detail': 'There are no rows to save.'}, status=400)

        classes = {c.name.lower(): c for c in SchoolClass.objects.all()}
        created, skipped, errors = [], [], []

        with transaction.atomic():
            for i, row in enumerate(rows):
                v = {k: (row.get(k) or '').strip() for k in FIELD_KEYS}
                if not v['full_name']:
                    errors.append({'row': i, 'detail': 'No name — row skipped.'})
                    continue
                adm = v['admission_no']
                if adm and Student.objects.filter(admission_no=adm).exists():
                    skipped.append({'row': i, 'name': v['full_name'],
                                    'detail': f'{adm} already belongs to another pupil.'})
                    continue
                if not adm and Student.objects.filter(
                        full_name__iexact=v['full_name'],
                        date_of_birth=v['date_of_birth'] or None).exists():
                    skipped.append({'row': i, 'name': v['full_name'],
                                    'detail': 'A pupil with this name and date of birth is already on roll.'})
                    continue

                student = Student.objects.create(
                    full_name=v['full_name'],
                    admission_no=adm or _next_admission_no(),
                    gender=v['gender'] or 'M',
                    date_of_birth=v['date_of_birth'] or None,
                    school_class=classes.get(v['class_name'].lower()),
                )
                if v['guardian_name'] or v['guardian_phone'] or v['address']:
                    Guardian.objects.create(
                        student=student,
                        name=v['guardian_name'] or f"{v['full_name'].split()[-1]} family",
                        phone=v['guardian_phone'], email=v['guardian_email'],
                        address=v['address'], is_primary=True)
                created.append({'id': student.id, 'name': student.full_name,
                                'admission_no': student.admission_no})

        log_audit(request.user, 'import.students',
                  summary=f'Imported {len(created)} pupil(s) from a file',
                  entity='Student', details={'created': len(created), 'skipped': len(skipped)})
        return Response({'created': created, 'skipped': skipped, 'errors': errors,
                         'created_count': len(created)})


# ───────────────────────────── Pupil documents ─────────────────────────────
def _doc_payload(d, request=None):
    # Never the raw /media/ path: a birth certificate or a guardian's ID
    # behind a guessable URL is readable by anyone who is not signed in.
    # Everything goes through the download view, which checks permission.
    url = f'/api/v1/student-documents/{d.id}/download/'
    if request is not None:
        url = request.build_absolute_uri(url)
    return {
        'id': d.id, 'student': d.student_id, 'kind': d.kind,
        'kind_label': d.get_kind_display(), 'title': d.display_name,
        'url': url, 'content_type': d.content_type, 'size_bytes': d.size_bytes,
        'notes': d.notes, 'uploaded_at': d.uploaded_at,
        'uploaded_by': d.uploaded_by.full_name if d.uploaded_by else '',
        'has_text': bool(d.extracted_text),
    }


class StudentDocumentsView(APIView):
    """A pupil's papers: list and attach."""
    permission_classes = [StudentPermission]

    def get(self, request, pk):
        docs = StudentDocument.objects.filter(student_id=pk).select_related('uploaded_by')
        return Response({
            'documents': [_doc_payload(d, request) for d in docs],
            'kinds': [{'value': v, 'label': l} for v, l in StudentDocument.Kind.choices],
        })

    def post(self, request, pk):
        student = Student.objects.filter(pk=pk).first()
        if not student:
            return Response({'detail': 'Pupil not found.'}, status=404)
        upload = request.FILES.get('file')
        if not upload:
            return Response({'detail': 'Choose a file to attach.'}, status=400)
        problem = _check_upload(upload, ALLOWED_DOC_EXT)
        if problem:
            return Response({'detail': problem}, status=400)

        doc = StudentDocument(
            student=student,
            kind=request.data.get('kind') or StudentDocument.Kind.OTHER,
            title=(request.data.get('title') or '').strip(),
            notes=(request.data.get('notes') or '').strip(),
            content_type=getattr(upload, 'content_type', '') or '',
            size_bytes=upload.size,
            uploaded_by=request.user if request.user.is_authenticated else None,
        )
        # Keep whatever text can be read, so the paper is searchable later.
        try:
            data = upload.read()
            upload.seek(0)
            parsed = extract(upload.name, data)
            text = '\n'.join(parsed.get('paragraphs') or [])[:20000]
            doc.extracted_text = text
        except Exception:
            pass
        doc.file = upload
        doc.save()
        log_audit(request.user, 'student.document', entity='StudentDocument', object_id=doc.id,
                  summary=f'Attached {doc.get_kind_display()} to {student.full_name}')
        return Response(_doc_payload(doc, request), status=201)


class StudentDocumentDetailView(APIView):
    permission_classes = [IsSchoolAdmin]

    def delete(self, request, pk):
        doc = StudentDocument.objects.filter(pk=pk).first()
        if not doc:
            return Response({'detail': 'Document not found.'}, status=404)
        name, student = doc.get_kind_display(), doc.student.full_name
        doc.file.delete(save=False)
        doc.delete()
        log_audit(request.user, 'student.document_delete', entity='StudentDocument',
                  summary=f'Removed {name} from {student}')
        return Response(status=204)


class StudentDocumentDownloadView(APIView):
    """Hand over a pupil's document, but only to someone allowed to see it.

    Staff with access to pupil records, and a guardian looking at their
    own child. The file itself lives outside the web root's reach, so
    this view is the only way to it.
    """
    permission_classes = [StudentPermission]

    def get(self, request, pk):
        doc = StudentDocument.objects.filter(pk=pk).select_related('student').first()
        if not doc or not doc.file:
            raise Http404
        user = request.user
        if not (user.is_super_admin or user.can_access('students')):
            # A parent may fetch their own child's papers and nothing else.
            from api.views.portal import children_for_user
            if doc.student_id not in {c.id for c in children_for_user(user)}:
                raise Http404
        try:
            fh = doc.file.open('rb')
        except (FileNotFoundError, OSError):
            raise Http404
        response = FileResponse(
            fh, content_type=doc.content_type or 'application/octet-stream')
        # as an attachment: an uploaded .html or .svg shown inline would
        # run its own script on this origin.
        filename = doc.display_name.replace('"', '')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        return response
