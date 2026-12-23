"""Deep-index MIT OpenCourseWare courses into the SIONAI brain.

MIT OCW publishes every course at ocw.mit.edu/courses/<slug>/ with a
/pages/ tree containing lecture notes, readings and assignments. Walk a
curated short-list of SHS-relevant courses, discover each course's pages
via the sitemap link, and index each page as its own Document.

License: CC BY-NC-SA 4.0 (MIT OCW).

    python manage.py sync_mit_ocw_deep
    python manage.py sync_mit_ocw_deep --only 8-01sc
    python manage.py sync_mit_ocw_deep --max-pages 30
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
TIMEOUT = 25
BASE = 'https://ocw.mit.edu'

COURSES = [
    ('8-01sc-classical-mechanics-fall-2016',             'Physics',     'SHS'),
    ('8-02-physics-ii-electricity-and-magnetism-spring-2007', 'Physics', 'SHS'),
    ('5-111sc-principles-of-chemical-science-fall-2014', 'Chemistry',   'SHS'),
    ('5-112-principles-of-chemical-science-fall-2005',   'Chemistry',   'SHS'),
    ('7-012-introduction-to-biology-fall-2004',          'Biology',     'SHS'),
    ('7-013-introductory-biology-spring-2013',           'Biology',     'SHS'),
    ('18-01sc-single-variable-calculus-fall-2010',       'Mathematics', 'SHS'),
    ('18-02sc-multivariable-calculus-fall-2010',         'Mathematics', 'SHS'),
    ('18-06sc-linear-algebra-fall-2011',                 'Mathematics', 'SHS'),
    ('18-05-introduction-to-probability-and-statistics-spring-2014', 'Mathematics', 'SHS'),
    ('14-01sc-principles-of-microeconomics-fall-2011',   'Economics',   'SHS'),
    ('14-02-principles-of-macroeconomics-spring-2014',   'Economics',   'SHS'),
]

_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)
_TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
_H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)
_PAGE_HREF_RE = re.compile(r'href="(/courses/[^"#?]+/pages/[^"#?]+)"', re.I)


def _get(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status(); return r.text
    except requests.RequestException as e:
        log.warning('ocw %s failed: %s', url, e); return ''


def _text(html: str) -> str:
    html = _SCRIPT_RE.sub(' ', html); html = _STYLE_RE.sub(' ', html)
    for t in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{t}>', '\n', html, flags=re.I)
    s = _TAG_RE.sub(' ', html); s = _WS_RE.sub(' ', s)
    return _BLANK_RE.sub('\n\n', s).strip()


def _main(html: str) -> str:
    m = _MAIN_RE.search(html); return _text(m.group(0) if m else html)


def _title(html: str) -> str:
    m = _H1_RE.search(html)
    if m: return _text(m.group(1))[:200]
    m2 = _TITLE_RE.search(html)
    return (m2.group(1).strip() if m2 else '').split('|')[0].strip()


def _discover(course: str) -> list[str]:
    html = _get(f'{BASE}/courses/{course}/')
    if not html: return []
    out, seen = [], set()
    for m in _PAGE_HREF_RE.finditer(html):
        href = m.group(1)
        if course not in href: continue
        full = BASE + href
        if full in seen: continue
        seen.add(full); out.append(full)
    return out


class Command(BaseCommand):
    help = 'Deep-index MIT OpenCourseWare courses.'

    def add_arguments(self, p):
        p.add_argument('--only', default='')
        p.add_argument('--max-pages', type=int, default=25)
        p.add_argument('--limit', type=int, default=0)
        p.add_argument('--sleep', type=int, default=350)
        p.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = opts['only'].lower()
        max_pages = opts['max_pages']
        target_limit = opts['limit']
        sleep_s = opts['sleep'] / 1000.0
        dry = opts['dry_run']

        courses = [c for c in COURSES if not only or only in c[0]]
        self.stdout.write(self.style.NOTICE(f'Courses: {len(courses)}'))

        i_cnt = s_cnt = f_cnt = 0
        for slug, subject, level in courses:
            self.stdout.write(self.style.NOTICE(f'\n── {slug} ──'))
            urls = _discover(slug)
            if max_pages: urls = urls[:max_pages]
            self.stdout.write(f'  {len(urls)} pages')
            for i, url in enumerate(urls, 1):
                if dry: self.stdout.write(f'    [{i}] {url}'); continue
                html = _get(url); time.sleep(sleep_s)
                if not html: f_cnt += 1; continue
                body = _main(html)
                if not body or len(body) < 400: f_cnt += 1; continue
                title = _title(html) or url.rsplit('/', 1)[-1].replace('-', ' ').title()
                try:
                    r = upsert_document(
                        source_slug='mit-ocw', source_name='MIT OpenCourseWare',
                        title=f'MIT OCW — {title}'[:290], url=url, text=body,
                        level=level, subject=subject,
                        language='en', license='CC BY-NC-SA 4.0',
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
