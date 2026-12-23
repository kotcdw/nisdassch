"""Index Project Gutenberg's science shelf into the SIONAI brain.

Project Gutenberg publishes 70,000+ public-domain ebooks, categorised by
subject (/ebooks/subject/<name>). We walk the Science, Mathematics,
Biology, Physics, Chemistry, Astronomy and History-of-science shelves and
index the plain-text version of each book as its own Document. Public
domain means these never need licence stamps.

    python manage.py sync_gutenberg_science
    python manage.py sync_gutenberg_science --only astronomy
    python manage.py sync_gutenberg_science --max-books 20
"""
from __future__ import annotations

import logging
import re
import time

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 30
BASE = 'https://www.gutenberg.org'

# Subject shelves — Gutenberg has a BookShelf and Subject index.
SHELVES = [
    ('Science',                'Science',     'SHS'),
    ('Astronomy',              'Science',     'SHS'),
    ('Biology',                'Biology',     'SHS'),
    ('Chemistry',              'Chemistry',   'SHS'),
    ('Physics',                'Physics',     'SHS'),
    ('Mathematics',            'Mathematics', 'SHS'),
    ('Natural history',        'Biology',     'SHS'),
    ('Geology',                'Science',     'SHS'),
]

_BOOK_LINK_RE = re.compile(r'href="/ebooks/(\d+)"', re.I)
_TAG_RE = re.compile(r'<[^>]+>')
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')


def _get(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status(); return r.text
    except requests.RequestException as e:
        log.warning('gutenberg %s failed: %s', url, e); return ''


def _list_books(subject: str, limit: int) -> list[str]:
    """Walk a subject page and return a list of book-id strings."""
    url = f'{BASE}/ebooks/subject/{subject.replace(" ", "+")}'
    html = _get(url)
    out, seen = [], set()
    for m in _BOOK_LINK_RE.finditer(html):
        bid = m.group(1)
        if bid in seen: continue
        seen.add(bid); out.append(bid)
        if limit and len(out) >= limit: break
    return out


def _fetch_book_meta(book_id: str) -> tuple[str, str]:
    """Return (title, author) from the book's landing page."""
    html = _get(f'{BASE}/ebooks/{book_id}')
    title = author = ''
    # Gutenberg uses <h1 itemprop="name"> or similar — tolerant match
    m = re.search(r'<h1[^>]*>([\s\S]*?)</h1>', html, re.I)
    if m: title = _TAG_RE.sub(' ', m.group(1)).strip()
    m2 = re.search(r'<a[^>]+rel="marcrel:aut"[^>]*>([^<]+)</a>', html, re.I)
    if m2: author = m2.group(1).strip()
    return title[:200], author[:100]


def _fetch_book_text(book_id: str) -> str:
    """Try the plain-text form of a Gutenberg book, with a few known URL shapes."""
    candidates = [
        f'{BASE}/cache/epub/{book_id}/pg{book_id}.txt',
        f'{BASE}/files/{book_id}/{book_id}-0.txt',
        f'{BASE}/files/{book_id}/{book_id}.txt',
    ]
    for url in candidates:
        try:
            r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
            if r.status_code == 200 and len(r.text) > 2000:
                return _strip_header_footer(r.text)
        except requests.RequestException:
            continue
    return ''


_HEADER_RE = re.compile(r'\*\*\*\s*START OF (?:THE|THIS) PROJECT GUTENBERG[^\n]*\*\*\*', re.I)
_FOOTER_RE = re.compile(r'\*\*\*\s*END OF (?:THE|THIS) PROJECT GUTENBERG[^\n]*\*\*\*', re.I)


def _strip_header_footer(text: str) -> str:
    """Trim Gutenberg's boilerplate wrapper so only the book body is indexed."""
    m = _HEADER_RE.search(text)
    if m: text = text[m.end():]
    m2 = _FOOTER_RE.search(text)
    if m2: text = text[:m2.start()]
    text = _WS_RE.sub(' ', text)
    return _BLANK_RE.sub('\n\n', text).strip()


class Command(BaseCommand):
    help = "Index Project Gutenberg's science shelves."

    def add_arguments(self, p):
        p.add_argument('--only', default='', help='One subject name substring')
        p.add_argument('--max-books', type=int, default=10,
                       help='Max books per subject (default 10)')
        p.add_argument('--limit', type=int, default=0)
        p.add_argument('--sleep', type=int, default=500)
        p.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = opts['only'].lower()
        max_books = max(0, opts['max_books'])
        target_limit = max(0, opts['limit'])
        sleep_s = max(0, opts['sleep']) / 1000.0
        dry = opts['dry_run']

        shelves = [s for s in SHELVES if not only or only in s[0].lower()]
        self.stdout.write(self.style.NOTICE(f'Shelves: {len(shelves)}'))

        i_cnt = s_cnt = f_cnt = 0
        for shelf, subject, level in shelves:
            self.stdout.write(self.style.NOTICE(f'\n── {shelf} ──'))
            ids = _list_books(shelf, limit=max_books)
            self.stdout.write(f'  {len(ids)} books on shelf')
            for i, book_id in enumerate(ids, 1):
                time.sleep(sleep_s)
                title, author = _fetch_book_meta(book_id)
                if not title: f_cnt += 1; continue
                url = f'{BASE}/ebooks/{book_id}'
                if dry: self.stdout.write(f'    [{i}] {title}'); continue
                text = _fetch_book_text(book_id)
                if not text or len(text) < 2000:
                    self.stdout.write(f'    – [{i}] no plain-text form for {title[:50]}')
                    f_cnt += 1; continue
                display_title = f'Gutenberg #{book_id} — {title}' + (f' (by {author})' if author else '')
                try:
                    r = upsert_document(
                        source_slug='gutenberg', source_name='Project Gutenberg',
                        title=display_title[:290], url=url, text=text,
                        level=level, subject=subject,
                        language='en', license='Public Domain',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'    ✗ {e}')); f_cnt += 1; continue
                if r.get('status') == 'unchanged': s_cnt += 1
                else:
                    i_cnt += 1
                    self.stdout.write(self.style.SUCCESS(f'    ✓ [{i}] {title[:60]} ({r.get("chunks", 0)})'))
                if target_limit and i_cnt >= target_limit:
                    self.stdout.write(self.style.WARNING('\n--limit reached.'))
                    break
            if target_limit and i_cnt >= target_limit: break

        self.stdout.write(self.style.SUCCESS(f'\nDone. {i_cnt} new, {s_cnt} unchanged, {f_cnt} failed.'))
