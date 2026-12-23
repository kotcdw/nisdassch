"""Deep-index Siyavula open textbooks into the SIONAI brain.

Siyavula publishes CC BY textbooks at siyavula.com/read with clean HTML
pages per section. Walks each book's TOC from the entry page, pulls each
chapter + section, and indexes one Document per section.

    python manage.py sync_siyavula_deep
    python manage.py sync_siyavula_deep --only mathematics-grade-9
    python manage.py sync_siyavula_deep --max-pages 25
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
BASE = 'https://www.siyavula.com'

BOOKS = [
    ('natural-sciences-grade-7',  'Science',     'JHS'),
    ('natural-sciences-grade-8',  'Science',     'JHS'),
    ('natural-sciences-grade-9',  'Science',     'JHS'),
    ('mathematics-grade-7',       'Mathematics', 'JHS'),
    ('mathematics-grade-8',       'Mathematics', 'JHS'),
    ('mathematics-grade-9',       'Mathematics', 'JHS'),
    ('mathematics-grade-10',      'Mathematics', 'SHS'),
    ('mathematics-grade-11',      'Mathematics', 'SHS'),
    ('mathematics-grade-12',      'Mathematics', 'SHS'),
    ('physical-sciences-grade-10','Physics',     'SHS'),
    ('physical-sciences-grade-11','Physics',     'SHS'),
    ('physical-sciences-grade-12','Physics',     'SHS'),
    ('life-sciences-grade-10',    'Biology',     'SHS'),
    ('life-sciences-grade-11',    'Biology',     'SHS'),
    ('life-sciences-grade-12',    'Biology',     'SHS'),
]

_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)
_TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
_H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)
_SECTION_HREF_RE = re.compile(r'href="(/read/[^"#?]+)"', re.I)


def _get(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status(); return r.text
    except requests.RequestException as e:
        log.warning('siyavula %s failed: %s', url, e); return ''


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


def _discover(book: str) -> list[str]:
    html = _get(f'{BASE}/read/{book}')
    if not html: return []
    out, seen = [], set()
    for m in _SECTION_HREF_RE.finditer(html):
        href = m.group(1)
        if book not in href: continue
        full = BASE + href
        if full in seen or full.rstrip('/') == f'{BASE}/read/{book}'.rstrip('/'): continue
        seen.add(full); out.append(full)
    return out


class Command(BaseCommand):
    help = 'Deep-index Siyavula open textbooks.'

    def add_arguments(self, p):
        p.add_argument('--only', default='')
        p.add_argument('--max-pages', type=int, default=25)
        p.add_argument('--limit', type=int, default=0)
        p.add_argument('--sleep', type=int, default=300)
        p.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        only = opts['only'].lower(); max_pages = opts['max_pages']
        target_limit = opts['limit']; sleep_s = opts['sleep'] / 1000.0
        dry = opts['dry_run']

        books = [b for b in BOOKS if not only or only in b[0]]
        self.stdout.write(self.style.NOTICE(f'Books: {len(books)}'))

        i_cnt = s_cnt = f_cnt = 0
        for slug, subject, level in books:
            self.stdout.write(self.style.NOTICE(f'\n── {slug} ──'))
            urls = _discover(slug)
            if max_pages: urls = urls[:max_pages]
            self.stdout.write(f'  {len(urls)} sections')
            for i, url in enumerate(urls, 1):
                if dry: self.stdout.write(f'    [{i}] {url}'); continue
                html = _get(url); time.sleep(sleep_s)
                if not html: f_cnt += 1; continue
                body = _main(html)
                if not body or len(body) < 400: f_cnt += 1; continue
                title = _title(html) or url.rsplit('/', 1)[-1].replace('-', ' ').title()
                try:
                    r = upsert_document(
                        source_slug='siyavula', source_name='Siyavula',
                        title=f'Siyavula — {title}'[:290], url=url, text=body,
                        level=level, subject=subject,
                        language='en', license='CC BY',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'    ✗ {e}')); f_cnt += 1; continue
                if r.get('status') == 'unchanged': s_cnt += 1
                else:
                    i_cnt += 1
                    self.stdout.write(self.style.SUCCESS(f'    ✓ [{i}] {title[:60]} ({r.get("chunks", 0)})'))
                if target_limit and i_cnt >= target_limit:
                    self.stdout.write(self.style.WARNING(f'\n--limit reached.'))
                    break
            if target_limit and i_cnt >= target_limit: break

        self.stdout.write(self.style.SUCCESS(f'\nDone. {i_cnt} new, {s_cnt} unchanged, {f_cnt} failed.'))
