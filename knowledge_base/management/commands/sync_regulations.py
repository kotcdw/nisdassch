"""Index Ghana's education laws, regulations and teachers' codes.

Downloads each document (PDF or HTML), extracts text and embeds it into
pgvector so SIONAI can cite the legal basis for any school-policy question.

Sources are declared in REGULATIONS below — mix PDFs and HTML pages. Each
gets a source_slug (must exist in Source table — run seed_sources first),
a human title, a URL, and optional level/subject hints for retrieval filters.

    python manage.py sync_regulations
    python manage.py sync_regulations --only waec
    python manage.py sync_regulations --dry-run
"""
from __future__ import annotations

import logging
import re
import tempfile

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 45


REGULATIONS = [
    # ─── Ghana legal + regulatory foundations ───────────────────────────────
    {
        'source':  'moe-gh',
        'title':   'Education Act 2008 (Act 778)',
        'url':     'https://moe.gov.gh/wp-content/uploads/2018/09/Education-Act-778.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'moe-gh',
        'title':   'Education Regulations (LI 2174)',
        'url':     'https://moe.gov.gh/wp-content/uploads/2018/09/Education-Regulations-LI-2174.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'notce',
        'title':   'National Teachers\' Standards (Ghana)',
        'url':     'https://ntc.gov.gh/wp-content/uploads/2020/07/National-Teachers-Standards.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'notce',
        'title':   'Teachers\' Code of Professional Conduct',
        'url':     'https://ntc.gov.gh/wp-content/uploads/2020/07/Code-of-Professional-Conduct.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'notce',
        'title':   'Pre-Tertiary Teacher Professional Development and Management Policy',
        'url':     'https://ntc.gov.gh/wp-content/uploads/2020/07/PTPDM-Policy.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'ges',
        'title':   'GES Code of Ethics for Staff',
        'url':     'https://ges.gov.gh/wp-content/uploads/2021/01/Code-of-Ethics.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'ges',
        'title':   'Guidelines on Discipline in Schools',
        'url':     'https://ges.gov.gh/wp-content/uploads/2020/01/Discipline-Guidelines.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'ges',
        'title':   'School Health Education Programme (SHEP) Policy',
        'url':     'https://ges.gov.gh/wp-content/uploads/2019/05/SHEP-Policy.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'ges',
        'title':   'Inclusive Education Policy (Ghana)',
        'url':     'https://moe.gov.gh/wp-content/uploads/2019/03/Inclusive-Education-Policy.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'moe-gh',
        'title':   'Education Strategic Plan 2018-2030',
        'url':     'https://moe.gov.gh/wp-content/uploads/2019/01/Education-Strategic-Plan-2018-2030.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'moe-gh',
        'title':   'Gender-Responsive School Health Policy',
        'url':     'https://moe.gov.gh/wp-content/uploads/2019/06/Gender-School-Health-Policy.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    # ─── Assessment and examinations ────────────────────────────────────────
    {
        'source':  'waec',
        'title':   'BECE Core Subject Syllabus Overview',
        'url':     'https://www.waecgh.org/bece/',
        'kind':    'html',
        'license': 'Public — WAEC',
    },
    {
        'source':  'waec',
        'title':   'WASSCE Core Subject Syllabus Overview',
        'url':     'https://www.waecgh.org/wassce/',
        'kind':    'html',
        'license': 'Public — WAEC',
    },
    {
        'source':  'waec',
        'title':   'WAEC Rules and Regulations for Candidates',
        'url':     'https://www.waecgh.org/examinations-guide/',
        'kind':    'html',
        'license': 'Public — WAEC',
    },
    {
        'source':  'nabptex',
        'title':   'NABPTEX Assessment Framework',
        'url':     'https://nabptex.gov.gh/about-us/',
        'kind':    'html',
        'license': 'Public — Government of Ghana',
    },
    # ─── Child protection and safety ────────────────────────────────────────
    {
        'source':  'moe-gh',
        'title':   'Children\'s Act 1998 (Act 560)',
        'url':     'https://moe.gov.gh/wp-content/uploads/2018/09/Childrens-Act-560.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'ges',
        'title':   'Child Protection Policy for Schools',
        'url':     'https://ges.gov.gh/wp-content/uploads/2020/03/Child-Protection-Policy.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
    {
        'source':  'moe-gh',
        'title':   'Guidelines on Safeguarding in Education Institutions',
        'url':     'https://moe.gov.gh/wp-content/uploads/2021/06/Safeguarding-Guidelines.pdf',
        'kind':    'pdf',
        'license': 'Public — Government of Ghana',
    },
]


def _fetch_pdf(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('fetch failed %s: %s', url, e)
        return ''
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader
        except ImportError:
            return ''
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=True) as f:
        f.write(r.content)
        f.flush()
        try:
            reader = PdfReader(f.name)
            return '\n\n'.join((p.extract_text() or '') for p in reader.pages).strip()
        except Exception as e:
            log.warning('pdf parse failed %s: %s', url, e)
            return ''


_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')


def _fetch_html(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('html fetch failed %s: %s', url, e)
        return ''
    html = r.text
    # Strip scripts + styles entirely
    html = re.sub(r'<script[\s\S]*?</script>', ' ', html, flags=re.I)
    html = re.sub(r'<style[\s\S]*?</style>', ' ', html, flags=re.I)
    # Convert some block tags to newlines for readable chunking
    for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{tag}>', '\n', html, flags=re.I)
    # Strip the rest
    text = _TAG_RE.sub(' ', html)
    # Collapse whitespace
    text = _WS_RE.sub(' ', text)
    text = _BLANK_RE.sub('\n\n', text)
    return text.strip()


class Command(BaseCommand):
    help = 'Download + index Ghana education laws, regulations and teacher codes.'

    def add_arguments(self, parser):
        parser.add_argument('--only', default='', help='Restrict to one source slug (moe-gh / ges / notce / waec / nabptex)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = (opts['only'] or '').strip().lower()
        dry = opts['dry_run']

        indexed = skipped = failed = 0
        for item in REGULATIONS:
            if only and item['source'] != only:
                continue

            label = item['title']
            if dry:
                self.stdout.write(f'  would fetch {label}  ->  {item["url"]}')
                continue

            self.stdout.write(self.style.NOTICE(f'  Fetching {label}…'))

            text = _fetch_pdf(item['url']) if item['kind'] == 'pdf' else _fetch_html(item['url'])
            if not text or len(text) < 400:
                self.stdout.write(self.style.ERROR('    ✗ empty / too short, skipped'))
                failed += 1
                continue

            try:
                result = upsert_document(
                    source_slug=item['source'],
                    source_name=item['source'].upper(),
                    title=label, url=item['url'], text=text,
                    level='', subject='', language='en',
                    license=item.get('license', ''),
                )
            except Exception as e:
                self.stdout.write(self.style.ERROR(f'    ✗ ingest failed: {e}'))
                failed += 1
                continue

            status = result.get('status')
            chunks = result.get('chunks', 0)
            if status == 'unchanged':
                skipped += 1
                self.stdout.write(f'    – unchanged ({chunks} chunks already indexed)')
            else:
                indexed += 1
                self.stdout.write(self.style.SUCCESS(f'    ✓ {status}: {chunks} chunks'))

        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} indexed, {skipped} unchanged, {failed} failed '
            f'out of {len(REGULATIONS)} documents.'
        ))
