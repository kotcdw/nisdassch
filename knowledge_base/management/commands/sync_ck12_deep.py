"""Deep-index CK-12 FlexBooks into the SIONAI brain.

CK-12 serves its FlexBooks through a sitemap and renders each chapter as
HTML. For every curated book slug we:

  1. Fetch the book landing page to discover its chapter/section URL list.
  2. Fetch each chapter page and extract the main content.
  3. Ingest each chapter as its own Document.

License: CC BY-NC 3.0. Attribution preserved in Document.license.

    python manage.py sync_ck12_deep                    # curated 10 books
    python manage.py sync_ck12_deep --only ms-math     # one book
    python manage.py sync_ck12_deep --max-pages 20
    python manage.py sync_ck12_deep --limit 200
    python manage.py sync_ck12_deep --sleep 400
"""
from __future__ import annotations

import logging
import re
import time
import urllib.parse

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 25
BASE = 'https://www.ck12.org'

# Curated FlexBooks aligned to Ghana CCP (B6-B9) and WASSCE SHS
BOOKS = [
    ('ck-12-middle-school-math-concepts-grade-6/', 'Mathematics',  'Primary'),
    ('ck-12-middle-school-math-concepts-grade-7/', 'Mathematics',  'JHS'),
    ('ck-12-middle-school-math-concepts-grade-8/', 'Mathematics',  'JHS'),
    ('ck-12-basic-algebra-concepts/',              'Mathematics',  'SHS'),
    ('ck-12-algebra-i-concepts/',                  'Mathematics',  'SHS'),
    ('ck-12-algebra-ii/',                          'Mathematics',  'SHS'),
    ('ck-12-geometry-concepts/',                   'Mathematics',  'SHS'),
    ('ck-12-trigonometry-concepts/',               'Mathematics',  'SHS'),
    ('ck-12-basic-probability-and-statistics-concepts/', 'Mathematics', 'SHS'),

    ('ck-12-middle-school-life-science-20/',       'Science',      'JHS'),
    ('ck-12-middle-school-earth-science/',         'Science',      'JHS'),
    ('ck-12-middle-school-physical-science/',      'Science',      'JHS'),
    ('ck-12-biology-concepts/',                    'Biology',      'SHS'),
    ('ck-12-chemistry-concepts/',                  'Chemistry',    'SHS'),
    ('ck-12-physics-concepts-intermediate/',       'Physics',      'SHS'),
    ('ck-12-earth-science-concepts/',              'Science',      'SHS'),
    ('ck-12-life-science-concepts-for-middle-school/', 'Science',  'JHS'),
]

_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)
_ARTICLE_RE = re.compile(r'<article[\s\S]*?</article>', re.I)
_TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
_H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)

# CK-12 chapter/section hrefs — match /section/ and /c/ (concept) paths
_SECTION_HREF_RE = re.compile(r'href="(/(?:c|book|concept)/[^"#?]+)"', re.I)


def _get(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.text
    except requests.RequestException as e:
        log.warning('ck12 fetch %s failed: %s', url, e)
        return ''


def _html_to_text(html: str) -> str:
    html = _SCRIPT_RE.sub(' ', html)
    html = _STYLE_RE.sub(' ', html)
    for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{tag}>', '\n', html, flags=re.I)
    text = _TAG_RE.sub(' ', html)
    text = _WS_RE.sub(' ', text)
    return _BLANK_RE.sub('\n\n', text).strip()


def _extract_main(html: str) -> str:
    m = _MAIN_RE.search(html) or _ARTICLE_RE.search(html)
    inner = m.group(0) if m else html
    return _html_to_text(inner)


def _extract_h1(html: str) -> str:
    m = _H1_RE.search(html)
    if m:
        return _html_to_text(m.group(1))[:200]
    m2 = _TITLE_RE.search(html)
    return (m2.group(1).strip() if m2 else '').split('|')[0].strip()


def _discover_sections(book_slug: str) -> list[str]:
    """Pull every section URL off the book landing page."""
    html = _get(f'{BASE}/book/{book_slug}')
    if not html:
        return []
    out, seen = [], set()
    for m in _SECTION_HREF_RE.finditer(html):
        href = m.group(1)
        if book_slug.rstrip('/') not in href and '/c/' not in href:
            continue
        full = BASE + href
        if full in seen:
            continue
        seen.add(full)
        out.append(full)
    return out


class Command(BaseCommand):
    help = 'Deep-index CK-12 FlexBooks (one Document per chapter).'

    def add_arguments(self, parser):
        parser.add_argument('--only', default='', help='Substring of book slug')
        parser.add_argument('--max-pages', type=int, default=25)
        parser.add_argument('--limit', type=int, default=0)
        parser.add_argument('--sleep', type=int, default=400)
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = opts['only'].lower()
        max_pages = max(0, opts['max_pages'])
        target_limit = max(0, opts['limit'])
        sleep_s = max(0, opts['sleep']) / 1000.0
        dry = opts['dry_run']

        books = [b for b in BOOKS if not only or only in b[0].lower()]
        self.stdout.write(self.style.NOTICE(f'Books: {len(books)}'))

        indexed = skipped = failed = 0
        for slug, subject, level in books:
            self.stdout.write(self.style.NOTICE(f'\n── {slug} ({subject} · {level}) ──'))
            urls = _discover_sections(slug.rstrip('/'))
            if max_pages:
                urls = urls[:max_pages]
            self.stdout.write(f'  {len(urls)} chapter URLs')
            if not urls:
                continue

            for i, url in enumerate(urls, 1):
                if dry:
                    self.stdout.write(f'    [{i:3d}] would fetch {url}')
                    continue
                html = _get(url)
                time.sleep(sleep_s)
                if not html:
                    failed += 1; continue
                body = _extract_main(html)
                if not body or len(body) < 400:
                    failed += 1; continue
                title = _extract_h1(html) or url.rsplit('/', 1)[-1].replace('-', ' ').title()
                try:
                    result = upsert_document(
                        source_slug='ck12', source_name='CK-12 Foundation',
                        title=f'CK-12 — {title}'[:290], url=url, text=body,
                        level=level, subject=subject,
                        language='en', license='CC BY-NC 3.0',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'    ✗ {e}')); failed += 1; continue

                status = result.get('status'); chunks = result.get('chunks', 0)
                if status == 'unchanged':
                    skipped += 1
                    self.stdout.write(f'    – [{i:3d}] {title[:60]} ({chunks})')
                else:
                    indexed += 1
                    self.stdout.write(self.style.SUCCESS(f'    ✓ [{i:3d}] {title[:60]} ({chunks})'))
                if target_limit and indexed >= target_limit:
                    self.stdout.write(self.style.WARNING(f'\nReached --limit {target_limit}.'))
                    self._report(indexed, skipped, failed); return
        self._report(indexed, skipped, failed)

    def _report(self, i, s, f):
        self.stdout.write(self.style.SUCCESS(f'\nDone. {i} new, {s} unchanged, {f} failed.'))
