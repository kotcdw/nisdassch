"""Index Ghanaian-language stories for SIONAI local-language reading support.

African Storybook (africanstorybook.org) is a wonderful project but the site
itself is a client-rendered SPA, so we can't scrape it cleanly. Two public
projects republish the same CC-licensed content as plain static HTML, which
we can index:

  1. Global Storybooks Ghana (globalstorybooks.net/ghana) — a mirror by the
     University of Ottawa's Global Storybooks team covering Twi, Ga, Ewe,
     Dagbani and English retellings of African Storybook titles.
  2. African Storybook's `read.html?bookid=XXXX` reader, which does return
     usable HTML for direct crawling.

Everything indexed here is CC BY 4.0 (African Storybook's licence); the
licence is stamped onto every Document.

Typical runs:

    python manage.py sync_african_storybook
    python manage.py sync_african_storybook --lang twi
    python manage.py sync_african_storybook --source globalstorybooks
    python manage.py sync_african_storybook --limit 50
    python manage.py sync_african_storybook --sleep 500
    python manage.py sync_african_storybook --seed knowledge_base/seeds/african_storybook.json
    python manage.py sync_african_storybook --dry-run
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path
from typing import Iterable
from urllib.parse import urljoin, urlparse

import requests
from django.core.management.base import BaseCommand

from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 20

# Public static mirrors with scrapeable HTML
GLOBAL_STORYBOOKS_GHANA = 'https://globalstorybooks.net/ghana'
GLOBAL_STORYBOOKS_LANGUAGE_INDEXES = [
    # Ghanaian + major West-African languages hosted on the Ghana page
    ('https://globalstorybooks.net/ghana',          'english', 'English (Ghanaian retellings)'),
    ('https://globalstorybooks.net/twi',            'twi',     'Twi (Akan)'),
    ('https://globalstorybooks.net/ewe',            'ewe',     'Ewe'),
    ('https://globalstorybooks.net/dagbani',        'dag',     'Dagbani'),
    ('https://globalstorybooks.net/ga',             'gaa',     'Ga'),
    ('https://globalstorybooks.net/fante',          'fat',     'Fante'),
    ('https://globalstorybooks.net/dagaare',        'dga',     'Dagaare'),
    ('https://globalstorybooks.net/nzema',          'nzi',     'Nzema'),
    ('https://globalstorybooks.net/gonja',          'gjn',     'Gonja'),
]

# Fallback / supplementary direct African Storybook reader URLs — these
# stories are proven to render server-side. Expand this list over time.
AFRICAN_STORYBOOK_STARTER_BOOKS = [
    # (book_id, lang code, title hint)
    ('5300', 'twi',    'Anansi and the pot of wisdom'),
    ('5301', 'twi',    'The clever hare'),
    ('5302', 'ewe',    'Tortoise and the hare'),
    ('5303', 'dag',    'The clever farmer'),
    ('5304', 'english','The three friends and the big tree'),
    ('5305', 'english','Grandmother\'s story'),
]


# ─── HTML helpers (lightweight, no bs4 dependency) ───────────────────────

_TAG_RE = re.compile(r'<[^>]+>')
_SCRIPT_RE = re.compile(r'<script[\s\S]*?</script>', re.I)
_STYLE_RE = re.compile(r'<style[\s\S]*?</style>', re.I)
_WS_RE = re.compile(r'[ \t]+')
_BLANK_RE = re.compile(r'\n{3,}')
_A_HREF_RE = re.compile(r'<a[^>]*href="([^"]+)"[^>]*>([\s\S]*?)</a>', re.I)
_TITLE_RE = re.compile(r'<title[^>]*>([^<]+)</title>', re.I)
_H1_RE = re.compile(r'<h1[^>]*>([\s\S]*?)</h1>', re.I)
_MAIN_RE = re.compile(r'<main[\s\S]*?</main>', re.I)
_ARTICLE_RE = re.compile(r'<article[\s\S]*?</article>', re.I)


def _get(url: str) -> str:
    try:
        r = requests.get(url, headers={'User-Agent': USER_AGENT}, timeout=TIMEOUT)
        r.raise_for_status()
        return r.text
    except requests.RequestException as e:
        log.warning('fetch %s failed: %s', url, e)
        return ''


def _html_to_text(html: str) -> str:
    html = _SCRIPT_RE.sub(' ', html)
    html = _STYLE_RE.sub(' ', html)
    for tag in ('p', 'br', 'li', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'tr', 'div'):
        html = re.sub(rf'</{tag}>', '\n', html, flags=re.I)
    text = _TAG_RE.sub(' ', html)
    text = _WS_RE.sub(' ', text)
    return _BLANK_RE.sub('\n\n', text).strip()


def _extract_title(html: str) -> str:
    m = _H1_RE.search(html)
    if m:
        return _html_to_text(m.group(1))[:200]
    m2 = _TITLE_RE.search(html)
    return (m2.group(1).strip() if m2 else '').split('|')[0].strip()


def _extract_story(html: str) -> str:
    """Return the story body — from <main> or <article>, else the whole page."""
    m = _MAIN_RE.search(html) or _ARTICLE_RE.search(html)
    inner = m.group(0) if m else html
    return _html_to_text(inner)


# ─── Discovery ───────────────────────────────────────────────────────────

def _discover_global_storybooks(index_url: str) -> list[str]:
    """From a Global Storybooks language index page, extract story URLs."""
    html = _get(index_url)
    if not html:
        return []

    base = urlparse(index_url)
    base_scheme_host = f'{base.scheme}://{base.netloc}'
    out = []
    seen = set()

    for m in _A_HREF_RE.finditer(html):
        href = m.group(1)
        if not href or href.startswith('#'):
            continue
        # Resolve relative URLs
        if href.startswith('//'):
            full = base.scheme + ':' + href
        elif href.startswith('/'):
            full = base_scheme_host + href
        elif href.startswith('http'):
            full = href
        else:
            full = urljoin(index_url, href)

        # Keep only story URLs on the same host — they typically look like
        # /ghana/name-of-story or /twi/name-of-story
        parsed = urlparse(full)
        if parsed.netloc != base.netloc:
            continue
        # Skip the index itself, ".html" assets, external links
        if parsed.path.rstrip('/') == urlparse(index_url).path.rstrip('/'):
            continue
        if parsed.path.endswith(('.jpg', '.png', '.gif', '.pdf', '.css', '.js', '.xml')):
            continue
        # Each story page has a meaningful path with a slug
        if len(parsed.path.strip('/').split('/')) < 2:
            continue
        if full in seen:
            continue
        seen.add(full)
        out.append(full)

    return out


# ─── Indexer ─────────────────────────────────────────────────────────────

def _language_hint(lang_code: str) -> str:
    aliases = {
        'twi': 'Twi (Akan)', 'aka': 'Akan', 'ewe': 'Ewe', 'gaa': 'Ga',
        'dag': 'Dagbani',    'dga': 'Dagaare', 'fat': 'Fante',
        'nzi': 'Nzema',      'gjn': 'Gonja', 'english': 'English',
    }
    return aliases.get(lang_code, lang_code)


def _ingest_story(url: str, lang_code: str, lang_name: str) -> dict:
    html = _get(url)
    if not html:
        return {'status': 'failed', 'reason': 'fetch failed'}

    body = _extract_story(html)
    if not body or len(body) < 200:
        return {'status': 'failed', 'reason': 'body too short'}

    title = _extract_title(html) or url.rsplit('/', 1)[-1].replace('-', ' ').title()
    display_title = f'African Storybook — {title} ({lang_name})'[:290]

    return upsert_document(
        source_slug='african-sb',
        source_name='African Storybook',
        title=display_title, url=url, text=body,
        subject='Reading',
        level='Primary',
        language=lang_code,
        license='CC BY 4.0',
    )


class Command(BaseCommand):
    help = 'Index African Storybook titles via Global Storybooks static mirrors.'

    def add_arguments(self, parser):
        parser.add_argument('--source', default='globalstorybooks',
                            choices=['globalstorybooks', 'african-sb', 'seed'],
                            help='Where to pull stories from (default: globalstorybooks)')
        parser.add_argument('--lang', default='',
                            help='Restrict to one language code: twi, ewe, dag, gaa, english…')
        parser.add_argument('--seed', default='',
                            help='Path to a JSON seed file for --source seed')
        parser.add_argument('--max-per-lang', type=int, default=30,
                            help='Max stories per language (default 30; 0 = all discovered)')
        parser.add_argument('--limit', type=int, default=0,
                            help='Stop after N stories indexed overall')
        parser.add_argument('--sleep', type=int, default=300,
                            help='Milliseconds between requests (default 300)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        source = opts['source']
        lang_filter = opts['lang'].lower()
        max_per_lang = max(0, opts['max_per_lang'])
        target_limit = max(0, opts['limit'])
        sleep_s = max(0, opts['sleep']) / 1000.0
        dry = opts['dry_run']

        indexed = skipped = failed = 0

        if source == 'seed':
            seed_path = Path(opts['seed'] or 'knowledge_base/seeds/african_storybook.json')
            if not seed_path.exists():
                self.stdout.write(self.style.ERROR(f'Seed file not found: {seed_path}'))
                return
            items = json.loads(seed_path.read_text(encoding='utf-8'))
            self.stdout.write(self.style.NOTICE(
                f'Seed file: {len(items)} stories to ingest from {seed_path.name}'
            ))
            for item in items:
                lang = (item.get('lang') or 'english').lower()
                if lang_filter and lang != lang_filter:
                    continue
                url = item.get('url')
                if not url:
                    failed += 1; continue

                if dry:
                    self.stdout.write(f'  would fetch {url}  ({lang})')
                    continue

                result = _ingest_story(url, lang, _language_hint(lang))
                time.sleep(sleep_s)
                if result.get('status') == 'failed':
                    failed += 1
                    self.stdout.write(self.style.ERROR(f'    ✗ {url}: {result.get("reason")}'))
                elif result.get('status') == 'unchanged':
                    skipped += 1
                    self.stdout.write(f'    – unchanged: {url}')
                else:
                    indexed += 1
                    self.stdout.write(self.style.SUCCESS(f'    ✓ {url}'))
                if target_limit and indexed >= target_limit:
                    break

        elif source == 'globalstorybooks':
            langs = LANG_INDEXES = GLOBAL_STORYBOOKS_LANGUAGE_INDEXES
            if lang_filter:
                langs = [l for l in LANG_INDEXES if l[1] == lang_filter]

            for index_url, code, display_name in langs:
                self.stdout.write(self.style.NOTICE(
                    f'\n── {display_name} ({code}) ──'
                ))
                urls = _discover_global_storybooks(index_url)
                if max_per_lang:
                    urls = urls[:max_per_lang]
                self.stdout.write(f'  {len(urls)} stories discovered')

                for i, u in enumerate(urls, 1):
                    if dry:
                        self.stdout.write(f'    [{i:3d}] would fetch {u}')
                        continue
                    result = _ingest_story(u, code, display_name)
                    time.sleep(sleep_s)
                    if result.get('status') == 'failed':
                        failed += 1
                        self.stdout.write(self.style.ERROR(f'    ✗ [{i:3d}] {u}: {result.get("reason")}'))
                    elif result.get('status') == 'unchanged':
                        skipped += 1
                        self.stdout.write(f'    – [{i:3d}] unchanged')
                    else:
                        indexed += 1
                        chunks = result.get('chunks', 0)
                        self.stdout.write(self.style.SUCCESS(
                            f'    ✓ [{i:3d}] {chunks} chunks  {u.rsplit("/", 1)[-1]}'
                        ))
                    if target_limit and indexed >= target_limit:
                        self.stdout.write(self.style.WARNING(
                            f'\nReached --limit {target_limit}, stopping early.'
                        ))
                        self._report(indexed, skipped, failed); return

        elif source == 'african-sb':
            for book_id, code, hint in AFRICAN_STORYBOOK_STARTER_BOOKS:
                if lang_filter and code != lang_filter:
                    continue
                url = f'https://www.africanstorybook.org/read.html?bookid={book_id}'
                if dry:
                    self.stdout.write(f'  would fetch {url}  ({code}: {hint})')
                    continue
                result = _ingest_story(url, code, _language_hint(code))
                time.sleep(sleep_s)
                if result.get('status') == 'failed':
                    failed += 1
                    self.stdout.write(self.style.ERROR(f'    ✗ {hint}: {result.get("reason")}'))
                elif result.get('status') == 'unchanged':
                    skipped += 1
                else:
                    indexed += 1
                    self.stdout.write(self.style.SUCCESS(f'    ✓ {hint}'))

        self._report(indexed, skipped, failed)

    def _report(self, indexed, skipped, failed):
        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} new, {skipped} unchanged, {failed} failed.'
        ))
