"""Bulk-index Wikipedia around the entire GES curriculum.

Walks every (subject, level) in GES_STRANDS, then every (strand, sub_strand),
searches Wikipedia for the top N hits, and embeds each article's plain-text
extract into pgvector. Deduplicates by article title across runs so repeated
sub-strands don't produce duplicate documents.

Typical runs:

    python manage.py sync_wikipedia_bulk                # top 3 per sub-strand, all
    python manage.py sync_wikipedia_bulk --per 10       # top 10, ~1200 articles
    python manage.py sync_wikipedia_bulk --only jhs     # only JHS curriculum
    python manage.py sync_wikipedia_bulk --subject Mathematics --per 5
    python manage.py sync_wikipedia_bulk --limit 100    # stop after 100 articles
    python manage.py sync_wikipedia_bulk --dry-run      # just list the plan
    python manage.py sync_wikipedia_bulk --sleep 200    # ms between requests

At --per 10 this pulls ~1,000 articles and produces ~8,000 chunks on first
run. Subsequent runs are nearly free: unchanged articles skip re-embed.
"""
from __future__ import annotations

import logging
import time
import urllib.parse

import requests
from django.core.management.base import BaseCommand

from ai_assistant.knowledge import GES_STRANDS
from ai_assistant.curriculum_sources import WIKIS
from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 15


def _search_titles(query: str, limit: int) -> list[str]:
    """Return top-N Wikipedia article titles for a search query."""
    try:
        r = requests.get(
            f"{WIKIS['wikipedia']}/w/api.php",
            params={
                'action': 'query', 'list': 'search', 'srsearch': query,
                'srlimit': limit, 'srnamespace': 0, 'srprop': '',
                'format': 'json',
            },
            timeout=TIMEOUT, headers={'User-Agent': USER_AGENT},
        )
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('wiki search %r failed: %s', query, e)
        return []
    hits = (r.json().get('query', {}) or {}).get('search', []) or []
    return [h.get('title', '') for h in hits if h.get('title')]


def _fetch_extract(title: str) -> str:
    """Return the plain-text extract of one Wikipedia article."""
    try:
        r = requests.get(
            f"{WIKIS['wikipedia']}/w/api.php",
            params={
                'action': 'query', 'prop': 'extracts', 'titles': title,
                'explaintext': 1, 'exsectionformat': 'plain',
                'redirects': 1, 'format': 'json',
            },
            timeout=TIMEOUT, headers={'User-Agent': USER_AGENT},
        )
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('wiki extract %r failed: %s', title, e)
        return ''
    pages = (r.json().get('query', {}) or {}).get('pages', {}) or {}
    for _, page in pages.items():
        text = page.get('extract') or ''
        if text:
            return text
    return ''


def _url_for(title: str) -> str:
    return f"{WIKIS['wikipedia']}/wiki/" + urllib.parse.quote(title.replace(' ', '_'))


def _plan(only_level: str, only_subject: str, per: int) -> list[dict]:
    """Expand GES_STRANDS into a flat list of {level, subject, strand, sub_strand}."""
    out = []
    for (subject, level), strands in GES_STRANDS.items():
        if only_level and level.lower() != only_level.lower():
            continue
        if only_subject and subject.lower() != only_subject.lower():
            continue
        for strand, sub_strands in strands:
            for sub in sub_strands:
                out.append({
                    'subject': subject, 'level': level,
                    'strand': strand, 'sub_strand': sub,
                    'query': f'{sub} {subject}',
                })
    return out


class Command(BaseCommand):
    help = 'Bulk-index Wikipedia across the GES curriculum (every strand, every sub-strand).'

    def add_arguments(self, parser):
        parser.add_argument('--per',   type=int, default=3,  help='Top N Wikipedia articles per sub-strand (1-10)')
        parser.add_argument('--limit', type=int, default=0,  help='Stop after N articles indexed total (0 = all)')
        parser.add_argument('--only',  default='',
                            help='Restrict to one level: kg, primary, jhs, shs')
        parser.add_argument('--subject', default='',
                            help='Restrict to one subject (e.g. Mathematics)')
        parser.add_argument('--sleep', type=int, default=120,
                            help='Milliseconds to wait between Wikipedia requests (default 120)')
        parser.add_argument('--dry-run', action='store_true')

    def handle(self, *args, **opts):
        per = max(1, min(opts['per'], 10))
        sleep_s = max(0, opts['sleep']) / 1000.0
        target_limit = opts['limit']
        dry = opts['dry_run']

        plan = _plan(opts['only'], opts['subject'], per)
        self.stdout.write(self.style.NOTICE(
            f'Plan: {len(plan)} sub-strands × top {per} articles  '
            f'(up to {len(plan) * per} Wikipedia articles)'
        ))

        indexed = skipped = failed = fetched_titles = 0
        seen_titles: set[str] = set()   # dedupe across sub-strands

        for i, item in enumerate(plan, 1):
            query = item['query']
            self.stdout.write(self.style.NOTICE(
                f'  [{i:3d}/{len(plan)}] {item["level"]:<7s} · {item["subject"][:14]:<14s} · {item["sub_strand"][:36]}'
            ))

            titles = _search_titles(query, limit=per)
            if not titles:
                continue
            time.sleep(sleep_s)

            for title in titles:
                if title in seen_titles:
                    continue
                seen_titles.add(title)

                if dry:
                    self.stdout.write(f'      would fetch: {title}')
                    continue

                text = _fetch_extract(title)
                time.sleep(sleep_s)
                if not text or len(text) < 400:
                    failed += 1
                    continue

                try:
                    result = upsert_document(
                        source_slug='wikipedia',
                        source_name='Wikipedia',
                        title=title, url=_url_for(title),
                        text=text,
                        level=item['level'],
                        subject=item['subject'],
                        language='en',
                        license='CC BY-SA 4.0',
                    )
                except Exception as e:
                    self.stdout.write(self.style.ERROR(f'        ✗ {title}: {e}'))
                    failed += 1
                    continue

                fetched_titles += 1
                status = result.get('status')
                chunks = result.get('chunks', 0)
                if status == 'unchanged':
                    skipped += 1
                    self.stdout.write(f'        – {title[:50]} ({chunks} chunks, cached)')
                else:
                    indexed += 1
                    self.stdout.write(self.style.SUCCESS(
                        f'        ✓ {title[:50]} ({chunks} chunks)'
                    ))

                if target_limit and fetched_titles >= target_limit:
                    self.stdout.write(self.style.WARNING(
                        f'\nReached --limit {target_limit}, stopping early.'
                    ))
                    self._report(indexed, skipped, failed, fetched_titles, len(seen_titles))
                    return

        self._report(indexed, skipped, failed, fetched_titles, len(seen_titles))

    def _report(self, indexed, skipped, failed, fetched, unique_titles):
        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} new, {skipped} unchanged, {failed} failed  '
            f'({fetched} articles total, {unique_titles} unique titles).'
        ))
