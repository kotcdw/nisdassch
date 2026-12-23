"""Index the top matches across all 6 wikis (Wikipedia, Wikibooks, Wikiversity,
Wiktionary, Wikiquote, Wikinews) for a curated list of Ghana-school topics.

Covers subjects a Ghanaian student is likely to study:
- Core: Maths, English, Science, Social Studies, RME
- Local: Ghanaian history, geography, government, culture, language
- SHS electives: Biology, Chemistry, Physics, Economics, Literature

Uses the MediaWiki REST + Action APIs — all free, no keys.

    python manage.py sync_wikis
    python manage.py sync_wikis --wiki wikipedia --per 3
"""
from __future__ import annotations

import logging
import urllib.parse

import requests
from django.core.management.base import BaseCommand

from ai_assistant.curriculum_sources import WIKIS
from knowledge_base.ingest import upsert_document

log = logging.getLogger(__name__)
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
TIMEOUT = 20


# Curated topics a Ghanaian secondary student is likely to look up.
TOPICS = [
    # Science
    ('Photosynthesis', 'Science'), ('Cell (biology)', 'Science'),
    ('Mitosis', 'Science'), ('Meiosis', 'Science'), ('DNA', 'Science'),
    ('Ecosystem', 'Science'), ('Food chain', 'Science'),
    ('Human digestive system', 'Science'), ('Human respiratory system', 'Science'),
    ('Human circulatory system', 'Science'), ('Electricity', 'Science'),
    ('Electromagnetism', 'Science'), ('Newton\'s laws of motion', 'Science'),
    ('Chemical bond', 'Science'), ('Periodic table', 'Science'),
    ('Acid-base reaction', 'Science'), ('Water cycle', 'Science'),
    ('Climate change', 'Science'), ('Gravity', 'Science'), ('Sound', 'Science'),

    # Mathematics
    ('Fraction (mathematics)', 'Mathematics'), ('Decimal', 'Mathematics'),
    ('Algebra', 'Mathematics'), ('Pythagorean theorem', 'Mathematics'),
    ('Quadratic equation', 'Mathematics'), ('Trigonometry', 'Mathematics'),
    ('Probability', 'Mathematics'), ('Statistics', 'Mathematics'),
    ('Geometry', 'Mathematics'), ('Calculus', 'Mathematics'),
    ('Function (mathematics)', 'Mathematics'),

    # English & Literature
    ('English grammar', 'English'), ('Noun', 'English'), ('Verb', 'English'),
    ('Tense', 'English'), ('Essay', 'English'), ('Poetry', 'English'),
    ('Simile', 'English'), ('Metaphor', 'English'),

    # Ghana-specific social studies / history / geography
    ('Ghana', 'Social Studies'), ('History of Ghana', 'Social Studies'),
    ('Kwame Nkrumah', 'Social Studies'), ('Yaa Asantewaa', 'Social Studies'),
    ('Ashanti Empire', 'Social Studies'), ('Gold Coast (British colony)', 'Social Studies'),
    ('Fourth Republic of Ghana', 'Social Studies'),
    ('Volta Lake', 'Social Studies'), ('Kakum National Park', 'Social Studies'),
    ('Cape Coast Castle', 'Social Studies'),
    ('Regions of Ghana', 'Social Studies'), ('Culture of Ghana', 'Social Studies'),
    ('Akan people', 'Social Studies'), ('Ewe people', 'Social Studies'),
    ('Ga people', 'Social Studies'), ('Dagbon', 'Social Studies'),
    ('Economy of Ghana', 'Social Studies'),

    # Religious & Moral Education
    ('Bible', 'RME'), ('Quran', 'RME'), ('African traditional religion', 'RME'),
    ('Homowo', 'RME'), ('Odwira festival', 'RME'), ('Damba', 'RME'),

    # ICT / Computing
    ('Computer', 'Computing'), ('Internet', 'Computing'),
    ('Operating system', 'Computing'), ('Algorithm', 'Computing'),
    ('Programming language', 'Computing'),
]


def _search_wiki(wiki_slug: str, query: str, limit: int = 2) -> list[str]:
    """Return a few best-match page titles from a given wiki."""
    base = WIKIS[wiki_slug]
    try:
        r = requests.get(
            f'{base}/w/api.php',
            params={'action': 'query', 'list': 'search', 'srsearch': query,
                    'srlimit': limit, 'format': 'json'},
            timeout=TIMEOUT, headers={'User-Agent': USER_AGENT},
        )
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('%s search for %r failed: %s', wiki_slug, query, e)
        return []
    return [h.get('title', '') for h in (r.json().get('query', {}) or {}).get('search', [])]


def _fetch_article_plain(wiki_slug: str, title: str) -> str:
    """Fetch the plain-text extract of a wiki article."""
    base = WIKIS[wiki_slug]
    try:
        r = requests.get(
            f'{base}/w/api.php',
            params={'action': 'query', 'prop': 'extracts', 'titles': title,
                    'explaintext': 1, 'exsectionformat': 'plain',
                    'redirects': 1, 'format': 'json'},
            timeout=TIMEOUT, headers={'User-Agent': USER_AGENT},
        )
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('%s extract for %r failed: %s', wiki_slug, title, e)
        return ''
    pages = (r.json().get('query', {}) or {}).get('pages', {})
    for _, page in pages.items():
        if page.get('extract'):
            return page['extract']
    return ''


class Command(BaseCommand):
    help = 'Index curated topics across Wikipedia, Wikibooks, Wikiversity and friends.'

    def add_arguments(self, parser):
        parser.add_argument('--wiki', default='', help='Only one wiki: wikipedia | wikibooks | wikiversity | wiktionary | wikiquote | wikinews')
        parser.add_argument('--per',  type=int, default=1, help='Max articles per (wiki, topic) pair')
        parser.add_argument('--limit', type=int, default=0, help='Stop after N topics (0 = all)')

    def handle(self, *args, **opts):
        wikis = [opts['wiki']] if opts['wiki'] else list(WIKIS.keys())
        wikis = [w for w in wikis if w in WIKIS]
        per   = max(1, min(opts['per'], 5))
        topics = TOPICS[: opts['limit']] if opts['limit'] else TOPICS

        indexed = skipped = failed = 0
        for topic, subject in topics:
            for wiki_slug in wikis:
                hits = _search_wiki(wiki_slug, topic, limit=per)
                for title in hits:
                    url = f'{WIKIS[wiki_slug]}/wiki/' + urllib.parse.quote(title.replace(' ', '_'))
                    self.stdout.write(self.style.NOTICE(
                        f'  {wiki_slug:12s} · {topic[:28]:28s} → {title[:40]}'
                    ))
                    text = _fetch_article_plain(wiki_slug, title)
                    if not text or len(text) < 400:
                        failed += 1; continue
                    try:
                        result = upsert_document(
                            source_slug=wiki_slug,
                            title=f'{title} ({wiki_slug})',
                            url=url, text=text,
                            subject=subject, language='en',
                            license='CC BY-SA',
                        )
                    except Exception as e:
                        self.stdout.write(self.style.ERROR(f'    ✗ {e}'))
                        failed += 1
                        continue
                    if result.get('status') == 'unchanged':
                        skipped += 1
                    else:
                        indexed += 1

        self.stdout.write(self.style.SUCCESS(
            f'\nDone. {indexed} indexed, {skipped} unchanged, {failed} failed.'
        ))
