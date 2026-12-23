"""Index Khan Academy lessons into the SIONAI brain.

Khan Academy publishes:

  1. A sitemap index at khanacademy.org/sitemap.xml that lists every lesson.
  2. Each lesson page embeds a __NEXT_DATA__ JSON blob with the raw content.

We walk a *curated* list of courses relevant to Ghanaian BECE/WASSCE students,
expand each course by reading the sitemap, and extract the readable lesson
content from __NEXT_DATA__. Falls back to plain HTML extraction when the
embedded JSON is missing or a different shape.

Everything is under CC BY-NC-SA 3.0 — attribution is preserved in each
Document.license.

Typical runs:

    python manage.py sync_khan_academy                    # top 10 courses
    python manage.py sync_khan_academy --only math
    python manage.py sync_khan_academy --max-pages 30     # sample
    python manage.py sync_khan_academy --limit 100
    python manage.py sync_khan_academy --sleep 400        # ms
    python manage.py sync_khan_academy --dry-run
"""
from __future__ import annotations

import gzip
import io
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from typing import Iterable

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 25
BASE = 'https://www.khanacademy.org'

# Curated course root-paths that match the Ghana syllabus. Each entry is
# (course path, subject, level, sitemap-section) — only paths *under* the
# course path are kept when walking the sitemap.
COURSES = [
    ('/math/arithmetic',            'Mathematics',    'Primary'),
    ('/math/early-math',            'Mathematics',    'KG'),
    ('/math/cc-1st-grade-math',     'Mathematics',    'Primary'),
    ('/math/cc-2nd-grade-math',     'Mathematics',    'Primary'),
    ('/math/cc-third-grade-math',   'Mathematics',    'Primary'),
    ('/math/cc-fourth-grade-math',  'Mathematics',    'Primary'),
    ('/math/cc-fifth-grade-math',   'Mathematics',    'Primary'),
    ('/math/cc-sixth-grade-math',   'Mathematics',    'JHS'),
    ('/math/cc-seventh-grade-math', 'Mathematics',    'JHS'),
    ('/math/cc-eighth-grade-math',  'Mathematics',    'JHS'),
    ('/math/algebra',               'Mathematics',    'SHS'),
    ('/math/algebra2',              'Mathematics',    'SHS'),
    ('/math/geometry',              'Mathematics',    'SHS'),
    ('/math/trigonometry',          'Mathematics',    'SHS'),
    ('/math/statistics-probability','Mathematics',    'SHS'),
    ('/math/precalculus',           'Mathematics',    'SHS'),

    ('/science/biology',            'Biology',        'SHS'),
    ('/science/ap-biology',         'Biology',        'SHS'),
    ('/science/high-school-biology','Biology',        'SHS'),
    ('/science/chemistry',          'Chemistry',      'SHS'),
    ('/science/ap-chemistry-beta',  'Chemistry',      'SHS'),
    ('/science/high-school-chemistry','Chemistry',    'SHS'),
    ('/science/physics',            'Physics',        'SHS'),
    ('/science/ap-physics-1',       'Physics',        'SHS'),
    ('/science/high-school-physics','Physics',        'SHS'),
    ('/science/ms-biology',         'Science',        'JHS'),
    ('/science/ms-physics',         'Science',        'JHS'),
    ('/science/ms-earth-and-space-science', 'Science','JHS'),

    ('/humanities/world-history',   'History',        'SHS'),
    ('/humanities/us-government-and-civics', 'Government','SHS'),
    ('/humanities/grammar',         'English',        'JHS'),
    ('/humanities/reading-for-literature', 'English', 'SHS'),

    ('/economics-finance-domain/macroeconomics', 'Economics','SHS'),
    ('/economics-finance-domain/microeconomics', 'Economics','SHS'),
    ('/economics-finance-domain/ap-macroeconomics','Economics','SHS'),
]

# Any lesson URL whose path does *not* start with a keep_prefix is dropped —
# this filters sitemap entries that aren't lessons (exercises, meta pages).
LESSON_SEGMENTS = ('/v/', '/a/', '/pr/', '/x/')


# ─── Sitemap walker ─────────────────────────────────────────────────────

_NS = {'sm': 'http://www.sitemaps.org/schemas/sitemap/0.9'}


def _get(url: str) -> bytes:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.content
    except requests.RequestException as e:
        log.warning('khan GET %s failed: %s', url, e)
        return b''


def _get_text(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.text
    except requests.RequestException as e:
        log.warning('khan GET %s failed: %s', url, e)
        return ''


def _read_sitemap(url: str) -> list[str]:
    """Return every <loc> URL in a sitemap, following .xml.gz compression."""
    raw = _get(url)
    if not raw:
        return []
    # Decompress if gzipped (either by Content-Encoding or by filename)
    try:
        if url.endswith('.gz') or raw[:2] == b'\x1f\x8b':
            raw = gzip.decompress(raw)
    except Exception as e:
        log.warning('gunzip %s failed: %s', url, e)
        return []
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        log.warning('sitemap parse %s failed: %s', url, e)
        return []

    # Index-of-sitemaps (nested)
    locs = []
    for sm in root.findall('sm:sitemap', _NS):
        loc = sm.find('sm:loc', _NS)
        if loc is not None and loc.text:
            locs.extend(_read_sitemap(loc.text.strip()))
    # Leaf sitemap
    for u in root.findall('sm:url', _NS):
        loc = u.find('sm:loc', _NS)
        if loc is not None and loc.text:
            locs.append(loc.text.strip())
    return locs


def _urls_for_course(all_urls: list[str], course_path: str, max_pages: int) -> list[str]:
    """From a flat list of sitemap URLs, keep the ones under `course_path`."""
    out = []
    for u in all_urls:
        path = u[len(BASE):] if u.startswith(BASE) else u
        if not path.startswith(course_path):
            continue
        # Prefer real lesson pages — videos (/v/), articles (/a/) and exercises
        if any(seg in path for seg in LESSON_SEGMENTS):
            out.append(u)
        elif path == course_path or path == course_path + '/':
            out.append(u)
    # Dedupe preserving order
    seen = set()
    uniq = [u for u in out if u not in seen and not seen.add(u)]
    return uniq[:max_pages] if max_pages else uniq


# ─── Page-level extraction ───────────────────────────────────────────────

_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id="__NEXT_DATA__"[^>]*>([\s\S]+?)</script>',
    re.I,
)
_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)


def _extract_lesson(html: str) -> tuple[str, str]:
    """Return (title, body_text) from a Khan Academy lesson page."""
    title = ''
    body = ''

    m = _NEXT_DATA_RE.search(html)
    if m:
        try:
            data = json.loads(m.group(1))
            title, body = _walk_next_data(data)
        except Exception as e:
            log.debug('next_data parse failed: %s', e)

    if not body:
        # Fall back to the rendered <main>…</main> content
        mm = _MAIN_RE.search(html)
        html_block = mm.group(0) if mm else html
        html_block = _SCRIPT_RE.sub(' ', html_block)
        html_block = _STYLE_RE.sub(' ', html_block)
        for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
            html_block = re.sub(rf'</{tag}>', '\n', html_block, flags=re.I)
        body = _TAG_RE.sub(' ', html_block)
        body = _WS_RE.sub(' ', body)
        body = _BLANK_RE.sub('\n\n', body).strip()

    if not title:
        # Grab the HTML <title>
        t = re.search(r'<title[^>]*>([^<]+)</title>', html, re.I)
        if t:
            title = t.group(1).split('|')[0].strip()

    return title, body


def _walk_next_data(obj) -> tuple[str, str]:
    """Walk __NEXT_DATA__ and surface any Khan lesson title + description/body."""
    titles, bodies = [], []

    def _visit(node):
        if isinstance(node, dict):
            for k, v in node.items():
                lk = k.lower()
                if lk in ('translateddescription', 'description', 'summary', 'body',
                         'translatedtitle', 'title') and isinstance(v, str):
                    if 'title' in lk:
                        titles.append(v)
                    else:
                        bodies.append(v)
                _visit(v)
        elif isinstance(node, list):
            for v in node:
                _visit(v)

    _visit(obj)
    title = titles[0].strip() if titles else ''
    # Join all body candidates, dedupe, cap at ~20k chars
    seen = set()
    parts = []
    for b in bodies:
        s = b.strip()
        if s and s not in seen and len(s) > 40:
            seen.add(s)
            parts.append(s)
    return title, ('\n\n'.join(parts))[:20000]


# ─── Command ────────────────────────────────────────────────────────────

class Command(BaseCommand):
    help = 'Index Khan Academy lessons into the SIONAI brain (sitemap-driven).'

    def add_arguments(self, parser):
        parser.add_argument('--only', default='',
                            help='Restrict by substring of the course path, e.g. "math" or "chemistry"')
        parser.add_argument('--max-pages', type=int, default=25,
                            help='Max lesson pages per course (default 25; 0 = all)')
        parser.add_argument('--limit', type=int, default=0,
                            help='Stop after N pages indexed overall')
        parser.add_argument('--sleep', type=int, default=350,
                            help='Milliseconds between requests (default 350)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = (opts['only'] or '').strip().lower()
        max_pages = max(0, opts['max_pages'])
        target_limit = max(0, opts['limit'])
        sleep_s = max(0, opts['sleep']) / 1000.0
        dry = opts['dry_run']

        courses = [c for c in COURSES if not only or only in c[0].lower() or only in c[1].lower()]
        self.stdout.write(self.style.NOTICE(
            f'Courses to walk: {len(courses)}'
        ))

        self.stdout.write('Fetching sitemap index …')
        all_urls = _read_sitemap(f'{BASE}/sitemap.xml')
        self.stdout.write(f'  got {len(all_urls)} URLs across Khan Academy')
        if not all_urls:
            self.stdout.write(self.style.ERROR('  no sitemap URLs returned — aborting'))
            return

        total_indexed = total_skipped = total_failed = 0

        for course_path, subject, level in courses:
            self.stdout.write(self.style.NOTICE(
                f'\n── {course_path}  ({subject} · {level}) ──'
            ))
            urls = _urls_for_course(all_urls, course_path, max_pages)
            self.stdout.write(f'  {len(urls)} lesson URLs match')
            if not urls:
                continue

            for i, url in enumerate(urls, 1):
                if dry:
                    self.stdout.write(f'    [{i:3d}] would fetch {url}')
                    continue

                html = _get_text(url)
                time.sleep(sleep_s)
                if not html:
                    total_failed += 1
                    continue

                title, body = _extract_lesson(html)
                if not body or len(body) < 400:
                    total_failed += 1
                    continue
                if not title:
                    title = url.rsplit('/', 1)[-1].replace('-', ' ').title()

                display_title = f'Khan Academy — {title}'[:290]
                try:
                    result = upsert_document(
                        source_slug='khan-academy',
                        source_name='Khan Academy',
                        title=display_title, url=url, text=body,
                        level=level, subject=subject,
                        language='en',
                        license='CC BY-NC-SA 3.0',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'    ✗ {title[:40]}: {e}'))
                    total_failed += 1
                    continue

                status = result.get('status')
                chunks = result.get('chunks', 0)
                if status == 'unchanged':
                    total_skipped += 1
                    self.stdout.write(f'    – [{i:3d}] {title[:62]}  ({chunks} chunks)')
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
            f'\nDone. {indexed} new, {skipped} unchanged, {failed} failed.'
        ))
