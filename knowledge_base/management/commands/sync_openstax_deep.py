"""Deep-index OpenStax textbooks — one Chunk per section, not per book.

The OpenStax reader at openstax.org/books/<slug>/pages/<page-id> is a
single-page app that renders HTML we can scrape chapter-by-chapter.
This command walks the book's page manifest, fetches each section, and
indexes each one as its own Document in the SIONAI brain. That means
retrieval returns a one-page answer from a specific chapter — not a
hundred chunks of an entire 800-page book.

Typical runs:

    python manage.py sync_openstax_deep                  # 15 default books
    python manage.py sync_openstax_deep --only biology-2e
    python manage.py sync_openstax_deep --max-pages 30   # sample each book
    python manage.py sync_openstax_deep --limit 200      # stop after 200 sections
    python manage.py sync_openstax_deep --sleep 400      # ms between requests
    python manage.py sync_openstax_deep --dry-run        # print the plan

Idempotent — content-hashed. Re-running a day later only re-embeds
sections OpenStax has edited.
"""
from __future__ import annotations

import logging
import re
import time
import urllib.parse
from typing import Iterable

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 25

# Curated OpenStax books with their CCP-aligned subject + target level.
# Order matters — the first few cover the biggest BECE/WASSCE audience.
BOOKS = [
    ('biology-2e',                      'Biology',            'SHS'),
    ('concepts-biology',                'Biology',            'SHS'),
    ('chemistry-2e',                    'Chemistry',          'SHS'),
    ('college-physics',                 'Physics',            'SHS'),
    ('algebra-and-trigonometry',        'Mathematics',        'SHS'),
    ('introductory-statistics',         'Mathematics',        'SHS'),
    ('calculus-volume-1',               'Mathematics',        'SHS'),
    ('calculus-volume-2',               'Mathematics',        'SHS'),
    ('precalculus-2e',                  'Mathematics',        'SHS'),
    ('prealgebra-2e',                   'Mathematics',        'JHS'),
    ('elementary-algebra-2e',           'Mathematics',        'SHS'),
    ('principles-economics-3e',         'Economics',          'SHS'),
    ('american-government-3e',          'Government',         'SHS'),
    ('world-history-volume-1',          'History',            'SHS'),
    ('world-history-volume-2',          'History',            'SHS'),
    ('introduction-sociology-3e',       'Social Studies',     'SHS'),
    ('microbiology',                    'Biology',            'SHS'),
    ('anatomy-and-physiology',          'Biology',            'SHS'),
    ('university-physics-volume-1',     'Physics',            'SHS'),
    ('university-physics-volume-2',     'Physics',            'SHS'),
]

READER_BASE = 'https://openstax.org'


# ─── HTML helpers (no bs4 dependency) ────────────────────────────────────

_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_PAGE_HREF_RE = re.compile(r'href="(/books/[^"]+/pages/[^"#?]+)"', re.I)
_TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
_H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)
_ARTICLE_RE = re.compile(r'<article[\s\S]*?</article>', re.I)


def _html_to_text(html: str) -> str:
    html = _SCRIPT_RE.sub(' ', html)
    html = _STYLE_RE.sub(' ', html)
    for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{tag}>', '\n', html, flags=re.I)
    text = _TAG_RE.sub(' ', html)
    text = _WS_RE.sub(' ', text)
    return _BLANK_RE.sub('\n\n', text).strip()


def _extract_main(html: str) -> str:
    """Pull the <main> or <article> content out of an OpenStax page."""
    m = _MAIN_RE.search(html) or _ARTICLE_RE.search(html)
    inner = m.group(0) if m else html
    return _html_to_text(inner)


def _extract_h1(html: str) -> str:
    m = _H1_RE.search(html)
    if not m:
        m2 = _TITLE_RE.search(html)
        return (m2.group(1).strip() if m2 else '').split('|')[0].strip()
    return _html_to_text(m.group(1)).strip()


# ─── OpenStax walker ─────────────────────────────────────────────────────

def _fetch(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.text
    except requests.RequestException as e:
        log.warning('openstax fetch failed %s: %s', url, e)
        return ''


def _discover_pages(book_slug: str) -> list[str]:
    """Discover every page slug for a book by walking its reader's index.

    Entry point: /books/<slug>/pages/preface — its navigation lists every
    other page. We dedupe and return relative paths like
    '1-1-themes-and-concepts-of-biology'.
    """
    # Try several entry pages — not every book calls the first chapter the
    # same thing, but at least one of these will exist and expose the TOC.
    candidates = ['preface', '1-introduction', 'index', 'chapter-1']
    html = ''
    for c in candidates:
        html = _fetch(f'{READER_BASE}/books/{book_slug}/pages/{c}')
        if html:
            break
    if not html:
        return []

    pages = []
    seen = set()
    for match in _PAGE_HREF_RE.finditer(html):
        href = match.group(1)
        # normalize: /books/biology-2e/pages/1-1-xxx  → slug '1-1-xxx'
        if f'/books/{book_slug}/pages/' not in href:
            continue
        slug = href.rsplit('/pages/', 1)[-1]
        slug = slug.strip().rstrip('/')
        if slug and slug not in seen:
            seen.add(slug)
            pages.append(slug)

    # Keep chapter/section order: '1-1-x' < '1-2-x' < '2-1-x'
    def _sort_key(s: str) -> tuple:
        parts = s.split('-')
        key = []
        for p in parts[:2]:   # first two segments usually chapter-section
            if p.isdigit():
                key.append(int(p))
            else:
                break
        return (len(key) == 0, tuple(key), s)
    pages.sort(key=_sort_key)
    return pages


def _normalise_title(page_slug: str, html_title: str, book_slug: str) -> str:
    """Make a clean, human title: 'Biology 2e — 1.1 Themes and Concepts'."""
    nice_book = book_slug.replace('-', ' ').title()
    section = html_title or page_slug.replace('-', ' ').title()
    return f'{nice_book} — {section}'[:290]


class Command(BaseCommand):
    help = 'Deep-index OpenStax textbooks chapter-by-chapter into the SIONAI brain.'

    def add_arguments(self, parser):
        parser.add_argument('--only', default='',
                            help='Restrict to one book slug (e.g. biology-2e)')
        parser.add_argument('--max-pages', type=int, default=0,
                            help='Only index the first N pages of each book (0 = all)')
        parser.add_argument('--limit', type=int, default=0,
                            help='Stop after N sections indexed total (0 = all)')
        parser.add_argument('--sleep', type=int, default=250,
                            help='Milliseconds between requests to openstax.org (default 250)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = (opts['only'] or '').strip()
        max_pages = max(0, opts['max_pages'])
        target_limit = max(0, opts['limit'])
        sleep_s = max(0, opts['sleep']) / 1000.0
        dry = opts['dry_run']

        books = [b for b in BOOKS if not only or b[0] == only]
        if only and not books:
            self.stdout.write(self.style.ERROR(f'Unknown book slug: {only}'))
            return

        self.stdout.write(self.style.NOTICE(
            f'Books to walk: {len(books)}  '
            f'({sum(1 for _, _, l in books if l == "SHS")} SHS · '
            f'{sum(1 for _, _, l in books if l == "JHS")} JHS)'
        ))

        total_indexed = total_skipped = total_failed = 0

        for book_slug, subject, level in books:
            self.stdout.write(self.style.NOTICE(
                f'\n── {book_slug}  ({subject} · {level}) ──'
            ))
            pages = _discover_pages(book_slug)
            if not pages:
                self.stdout.write(self.style.ERROR('  ✗ could not discover any pages'))
                continue

            if max_pages:
                pages = pages[:max_pages]
            self.stdout.write(f'  Found {len(pages)} pages')

            if dry:
                for i, p in enumerate(pages, 1):
                    self.stdout.write(f'    [{i:3d}] would fetch /{p}')
                continue

            for i, page_slug in enumerate(pages, 1):
                url = f'{READER_BASE}/books/{book_slug}/pages/{page_slug}'
                html = _fetch(url)
                time.sleep(sleep_s)
                if not html:
                    total_failed += 1
                    continue

                text = _extract_main(html)
                if not text or len(text) < 500:
                    total_failed += 1
                    continue

                title = _normalise_title(page_slug, _extract_h1(html), book_slug)

                try:
                    result = upsert_document(
                        source_slug='openstax',
                        source_name='OpenStax',
                        title=title, url=url, text=text,
                        level=level, subject=subject,
                        language='en',
                        license='CC BY',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'    ✗ {page_slug}: {e}'))
                    total_failed += 1
                    continue

                status = result.get('status')
                chunks = result.get('chunks', 0)
                if status == 'unchanged':
                    total_skipped += 1
                    self.stdout.write(f'    – [{i:3d}] {title[:62]}  ({chunks} chunks, cached)')
                else:
                    total_indexed += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'    ✓ [{i:3d}] {title[:62]}  ({chunks} chunks)'
                    ))

                if target_limit and total_indexed >= target_limit:
                    self.stdout.write(self.style.WARNING(
                        f'\nReached --limit {target_limit}, stopping early.'
                    ))
                    self._report(total_indexed, total_skipped, total_failed)
                    return

        self._report(total_indexed, total_skipped, total_failed)

    def _report(self, indexed, skipped, failed):
        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} new sections, {skipped} unchanged, {failed} failed.'
        ))
