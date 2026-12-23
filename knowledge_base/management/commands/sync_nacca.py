"""Download every NaCCa curriculum PDF, extract text and index into pgvector.

    python manage.py sync_nacca              # all 33 subjects
    python manage.py sync_nacca --only JHS   # one level only
    python manage.py sync_nacca --dry-run    # just print what would happen

Idempotent — the content hash is checked before re-embedding, so re-running
after a few days only re-embeds documents NaCCa has changed.
"""
from __future__ import annotations

import logging
import tempfile

import requests
from django.core.management.base import BaseCommand

from ai_assistant.curriculum_sources import NACCA_CURRICULUM
from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 45


def _extract_pdf_text(url: str) -> str:
    """Download a PDF and extract its text — best-effort, graceful on failure."""
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('nacca fetch failed %s: %s', url, e)
        return ''
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader   # fallback name
        except ImportError:
            log.error('pypdf is not installed. Run: pip install "pypdf>=4.0"')
            return ''
    with tempfile.NamedTemporaryFile(suffix='.pdf', delete=True) as f:
        f.write(r.content)
        f.flush()
        try:
            reader = PdfReader(f.name)
            pages = [page.extract_text() or '' for page in reader.pages]
            return '\n\n'.join(pages).strip()
        except Exception as e:
            log.warning('nacca pdf parse failed %s: %s', url, e)
            return ''


class Command(BaseCommand):
    help = 'Download + index all NaCCa curriculum PDFs into the SIONAI brain.'

    def add_arguments(self, parser):
        parser.add_argument('--only', default='', help='Restrict to one level: KG, Primary, JHS or SHS')
        parser.add_argument('--dry-run', action='store_true', help='Show what would happen without downloading.')

    def handle(self, *args, **opts):
        only_level = (opts['only'] or '').strip()
        dry = opts['dry_run']

        total = len(NACCA_CURRICULUM)
        indexed = skipped = failed = 0

        for (level, subject), url in NACCA_CURRICULUM.items():
            if only_level and level.lower() != only_level.lower():
                continue
            label = f'{level} · {subject}'

            if dry:
                self.stdout.write(f'  would fetch {label}  ->  {url}')
                continue

            self.stdout.write(self.style.NOTICE(f'  Fetching {label}…'))
            text = _extract_pdf_text(url)
            if not text or len(text) < 400:
                self.stdout.write(self.style.ERROR(f'    ✗ empty or too short, skipped'))
                failed += 1
                continue

            title = f'{level} {subject} Curriculum (NaCCa)'
            try:
                result = upsert_document(
                    source_slug='nacca',
                    source_name='NaCCa — National Council for Curriculum and Assessment',
                    title=title, url=url, text=text,
                    level=level, subject=subject,
                    language='en', license='Public — Government of Ghana',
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
                self.stdout.write(self.style.SUCCESS(
                    f'    ✓ {status}: {chunks} chunks embedded'
                ))

        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} indexed, {skipped} unchanged, {failed} failed '
            f'out of {total} curricula.'
        ))
