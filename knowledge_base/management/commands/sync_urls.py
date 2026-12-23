"""Index a bulk list of URLs (HTML or PDF) into the SIONAI brain.

Reads a JSON file of items:

    [
      {"source": "openstax", "title": "…", "url": "…",
       "level": "SHS", "subject": "Physics", "kind": "html",
       "license": "CC BY"},
      …
    ]

Then downloads, extracts, embeds. Idempotent — hash-checked.

    python manage.py sync_urls --file knowledge_base/seeds/openstax.json
    python manage.py sync_urls --file knowledge_base/seeds/all.json --limit 50
"""
from __future__ import annotations

import json
import logging
import re
import tempfile
from pathlib import Path

import requests
from django.core.management.base import BaseCommand, CommandError

from knowledge_base.ingest import upsert_document
from knowledge_base.models import Source

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 40


_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')


def _html_to_text(html: str) -> str:
    html = re.sub(r'<script[\s\S]*?</script>', ' ', html, flags=re.I)
    html = re.sub(r'<style[\s\S]*?</style>', ' ', html, flags=re.I)
    for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{tag}>', '\n', html, flags=re.I)
    text = _TAG_RE.sub(' ', html)
    text = _WS_RE.sub(' ', text)
    return _BLANK_RE.sub('\n\n', text).strip()


def _fetch(url: str, kind: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('fetch %s failed: %s', url, e)
        return ''
    if kind == 'pdf':
        try:
            from pypdf import PdfReader
        except ImportError:
            try:
                from PyPDF2 import PdfReader
            except ImportError:
                return ''
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=True) as f:
            f.write(r.content); f.flush()
            try:
                reader = PdfReader(f.name)
                return '\n\n'.join((p.extract_text() or '') for p in reader.pages).strip()
            except Exception as e:
                log.warning('pdf parse %s failed: %s', url, e)
                return ''
    return _html_to_text(r.text)


class Command(BaseCommand):
    help = 'Bulk-ingest a JSON list of URLs into the SIONAI brain.'

    def add_arguments(self, parser):
        parser.add_argument('--file', required=True, help='Path to JSON file of items')
        parser.add_argument('--limit', type=int, default=0, help='Stop after N items (0 = all)')
        parser.add_argument('--source', default='', help='Override the source slug for every item')

    def handle(self, *args, **opts):
        path = Path(opts['file'])
        if not path.exists():
            raise CommandError(f'File not found: {path}')
        items = json.loads(path.read_text(encoding='utf-8'))
        if opts['limit']:
            items = items[: opts['limit']]

        known_sources = set(Source.objects.values_list('slug', flat=True))
        override = (opts['source'] or '').strip()

        indexed = skipped = failed = 0
        for item in items:
            slug = override or item.get('source') or ''
            if slug not in known_sources:
                self.stdout.write(self.style.WARNING(
                    f'  ✗ unknown source "{slug}" — run seed_sources first; skipping {item.get("title", "")}'
                ))
                failed += 1
                continue

            title = item.get('title') or item.get('url') or '?'
            url = item.get('url')
            if not url:
                failed += 1; continue
            kind = item.get('kind') or ('pdf' if url.lower().endswith('.pdf') else 'html')

            self.stdout.write(self.style.NOTICE(f'  Fetching {title[:70]}…'))
            text = _fetch(url, kind)
            if not text or len(text) < 400:
                self.stdout.write(self.style.ERROR('    ✗ empty / too short'))
                failed += 1
                continue

            try:
                result = upsert_document(
                    source_slug=slug,
                    title=title, url=url, text=text,
                    level=item.get('level', ''), subject=item.get('subject', ''),
                    language=item.get('language', 'en'),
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
                self.stdout.write(f'    – unchanged ({chunks} chunks)')
            else:
                indexed += 1
                self.stdout.write(self.style.SUCCESS(f'    ✓ {status}: {chunks} chunks'))

        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} indexed, {skipped} unchanged, {failed} failed out of {len(items)}.'
        ))
