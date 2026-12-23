"""GES / NaCCa curriculum source fetcher for SIONAI Lesson Notes.

Pulls lesson-planning aids from three free, public sources:

  * nacca.gov.gh — official curriculum documents (PDFs).
  * ges.gov.gh — supplementary circulars and resources.
  * Wikipedia REST API — a plain-language background summary of the topic
    that the teacher can rewrite for the students.

Each lookup is cached in Redis (7 days for curriculum links, 24 h for
Wikipedia) so we respect the source servers and keep the Lesson Note
generator fast.
"""
from __future__ import annotations

import hashlib
import logging
import urllib.parse
from typing import Any

import requests
from django.core.cache import cache

log = logging.getLogger(__name__)

WIKI_SUMMARY = 'https://en.wikipedia.org/api/rest_v1/page/summary/'
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com)'
HTTP_TIMEOUT = 8

CACHE_TTL_LONG = 60 * 60 * 24 * 7   # 7 days for curriculum references
CACHE_TTL_SHORT = 60 * 60 * 24      # 24 h for Wikipedia background

# NaCCa publishes the national curriculum. These are the official landing pages
# teachers reference in their lesson notes. They are stable public URLs —
# adding one here lets SIONAI link straight to the syllabus for every subject.
NACCA_CURRICULUM = {
    # Kindergarten (KG) — Early Childhood curriculum
    ('KG', 'any'): 'https://nacca.gov.gh/wp-content/uploads/2019/09/KINDERGARTEN-2-YEARS.pdf',

    # Primary (B1–B6) — Common Core Programme (CCP)
    ('Primary', 'Mathematics'):        'https://nacca.gov.gh/wp-content/uploads/2019/09/MATHEMATICS-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'English Language'):   'https://nacca.gov.gh/wp-content/uploads/2019/09/ENGLISH-LANGUAGE-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Science'):            'https://nacca.gov.gh/wp-content/uploads/2019/09/SCIENCE-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Our World Our People'): 'https://nacca.gov.gh/wp-content/uploads/2019/09/OWOP-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Religious and Moral Education'): 'https://nacca.gov.gh/wp-content/uploads/2019/09/RELIGIOUS-AND-MORAL-EDUCATION-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Creative Arts'):      'https://nacca.gov.gh/wp-content/uploads/2019/09/CREATIVE-ARTS-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Physical Education'): 'https://nacca.gov.gh/wp-content/uploads/2019/09/PHYSICAL-EDUCATION-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',
    ('Primary', 'Computing'):          'https://nacca.gov.gh/wp-content/uploads/2019/09/COMPUTING-CURRICULUM-FOR-PRIMARY-SCHOOLS.pdf',

    # JHS (B7–B9) — Common Core Programme
    ('JHS', 'Mathematics'):            'https://nacca.gov.gh/wp-content/uploads/2020/09/MATHEMATICS-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'English Language'):       'https://nacca.gov.gh/wp-content/uploads/2020/09/ENGLISH-LANGUAGE-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Integrated Science'):     'https://nacca.gov.gh/wp-content/uploads/2020/09/INTEGRATED-SCIENCE-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Social Studies'):         'https://nacca.gov.gh/wp-content/uploads/2020/09/SOCIAL-STUDIES-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Religious and Moral Education'): 'https://nacca.gov.gh/wp-content/uploads/2020/09/RME-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Computing'):              'https://nacca.gov.gh/wp-content/uploads/2020/09/COMPUTING-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Creative Arts and Design'): 'https://nacca.gov.gh/wp-content/uploads/2020/09/CAD-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',
    ('JHS', 'Career Technology'):      'https://nacca.gov.gh/wp-content/uploads/2020/09/CAREER-TECHNOLOGY-COMMON-CORE-PROGRAMME-CURRICULUM.pdf',

    # SHS — Standards-Based Curriculum (2024 reform)
    ('SHS', 'Mathematics (Core)'):     'https://nacca.gov.gh/wp-content/uploads/2024/02/CORE-MATHEMATICS.pdf',
    ('SHS', 'English Language'):       'https://nacca.gov.gh/wp-content/uploads/2024/02/ENGLISH-LANGUAGE.pdf',
    ('SHS', 'Integrated Science'):     'https://nacca.gov.gh/wp-content/uploads/2024/02/INTEGRATED-SCIENCE.pdf',
    ('SHS', 'Social Studies'):         'https://nacca.gov.gh/wp-content/uploads/2024/02/SOCIAL-STUDIES.pdf',
    ('SHS', 'Biology'):                'https://nacca.gov.gh/wp-content/uploads/2024/02/BIOLOGY.pdf',
    ('SHS', 'Chemistry'):              'https://nacca.gov.gh/wp-content/uploads/2024/02/CHEMISTRY.pdf',
    ('SHS', 'Physics'):                'https://nacca.gov.gh/wp-content/uploads/2024/02/PHYSICS.pdf',
    ('SHS', 'Economics'):              'https://nacca.gov.gh/wp-content/uploads/2024/02/ECONOMICS.pdf',
    ('SHS', 'Government'):             'https://nacca.gov.gh/wp-content/uploads/2024/02/GOVERNMENT.pdf',
    ('SHS', 'Geography'):              'https://nacca.gov.gh/wp-content/uploads/2024/02/GEOGRAPHY.pdf',
    ('SHS', 'History'):                'https://nacca.gov.gh/wp-content/uploads/2024/02/HISTORY.pdf',
    ('SHS', 'Christian Religious Studies'): 'https://nacca.gov.gh/wp-content/uploads/2024/02/CRS.pdf',
    ('SHS', 'Islamic Religious Studies'): 'https://nacca.gov.gh/wp-content/uploads/2024/02/ISLAMIC-STUDIES.pdf',
    ('SHS', 'Literature in English'):  'https://nacca.gov.gh/wp-content/uploads/2024/02/LITERATURE-IN-ENGLISH.pdf',
    ('SHS', 'Elective Mathematics'):   'https://nacca.gov.gh/wp-content/uploads/2024/02/ELECTIVE-MATHEMATICS.pdf',
}

# Supplementary GES / WAEC pages that teachers routinely link to
AUXILIARY_LINKS = {
    'GES Home':               'https://ges.gov.gh/',
    'NaCCa Home':             'https://nacca.gov.gh/',
    'NaCCa Resources':        'https://nacca.gov.gh/resources/',
    'WAEC Ghana':             'https://waecgh.org/',
    'MoE Ghana':              'https://moe.gov.gh/',
    'icampus (MoE learning portal)': 'https://icampus.moe.gov.gh/',
}


def _normalise_level(level: str) -> str:
    level = (level or '').strip().upper()
    if level.startswith('KG') or level.startswith('KINDER'):
        return 'KG'
    if 'JHS' in level or 'JUNIOR' in level or level in {'B7', 'B8', 'B9'}:
        return 'JHS'
    if 'SHS' in level or 'SENIOR' in level or level in {'S1', 'S2', 'S3'}:
        return 'SHS'
    if 'PRIM' in level or level in {'B1', 'B2', 'B3', 'B4', 'B5', 'B6', 'P1', 'P2', 'P3', 'P4', 'P5', 'P6'}:
        return 'Primary'
    return level or 'JHS'


def curriculum_link(level: str, subject: str) -> dict[str, str] | None:
    """Return the official NaCCa PDF for a level + subject, if we have one."""
    lvl = _normalise_level(level)
    subj = (subject or '').strip()
    # Exact match first
    url = NACCA_CURRICULUM.get((lvl, subj))
    if url:
        return {'level': lvl, 'subject': subj, 'url': url, 'source': 'NaCCa'}
    # KG has one shared document
    if lvl == 'KG':
        return {'level': lvl, 'subject': 'Early Childhood', 'url': NACCA_CURRICULUM[('KG', 'any')], 'source': 'NaCCa'}
    # Case-insensitive secondary lookup
    s = subj.lower()
    for (l, k), u in NACCA_CURRICULUM.items():
        if l == lvl and k.lower() == s:
            return {'level': l, 'subject': k, 'url': u, 'source': 'NaCCa'}
    return None


def related_links(level: str, subject: str) -> list[dict[str, str]]:
    """Return a short list of helpful links to put at the bottom of a lesson note."""
    out = []
    main = curriculum_link(level, subject)
    if main:
        out.append({
            'label': f"NaCCa {main['level']} {main['subject']} Curriculum",
            'url':   main['url'],
            'kind':  'curriculum',
        })
    for label, url in AUXILIARY_LINKS.items():
        out.append({'label': label, 'url': url, 'kind': 'portal'})
    return out


# ---------------------------------------------------------------------------
# Wikipedia background summary
# ---------------------------------------------------------------------------

def _cache_key(prefix: str, query: str) -> str:
    digest = hashlib.sha256(f'{prefix}:{query}'.encode()).hexdigest()[:16]
    return f'sionai:curr:{prefix}:{digest}'


def wikipedia_summary(topic: str) -> dict[str, Any] | None:
    """Return a plain-language summary of the topic from Wikipedia (free, no key)."""
    topic = (topic or '').strip()
    if not topic:
        return None
    key = _cache_key('wiki', topic.lower())
    cached = cache.get(key)
    if cached is not None:
        return cached or None   # cache a negative result too
    slug = urllib.parse.quote(topic.replace(' ', '_'))
    try:
        r = requests.get(
            WIKI_SUMMARY + slug, timeout=HTTP_TIMEOUT,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
        )
        if r.status_code != 200:
            cache.set(key, {}, CACHE_TTL_SHORT)
            return None
    except requests.RequestException as e:
        log.warning('wikipedia fetch failed for %r: %s', topic, e)
        return None

    data = r.json() or {}
    if data.get('type') == 'disambiguation':
        cache.set(key, {}, CACHE_TTL_SHORT)
        return None
    out = {
        'title':   data.get('title') or topic,
        'summary': data.get('extract') or '',
        'url':     (data.get('content_urls') or {}).get('desktop', {}).get('page', '')
                   or f'https://en.wikipedia.org/wiki/{slug}',
        'thumb':   (data.get('thumbnail') or {}).get('source', ''),
    }
    cache.set(key, out, CACHE_TTL_SHORT)
    return out


def enrich_for_lesson(level: str, subject: str, strand: str = '',
                      sub_strand: str = '', indicator: str = '') -> dict[str, Any]:
    """Collect every free resource that helps a teacher plan this lesson.

    Returns a dict with:
      * curriculum — NaCCa curriculum PDF link for the level + subject
      * resources  — supplementary portals (GES, WAEC, MoE, icampus)
      * background — Wikipedia summary of the topic for teacher context
    """
    out = {
        'curriculum': curriculum_link(level, subject),
        'resources':  related_links(level, subject),
        'background': None,
    }
    # Pick the strongest topic for background lookup — sub-strand or indicator.
    topic = (sub_strand or '').strip() or (indicator or '').strip()
    if topic and 3 <= len(topic) <= 80:
        out['background'] = wikipedia_summary(topic)
    return out


# ---------------------------------------------------------------------------
# Multi-wiki search  (Wikipedia, Wiktionary, Wikibooks, Wikiversity, Wikiquote,
# Wikinews) — all share the MediaWiki REST + Action APIs, just on different
# subdomains.  Each wiki plays a different role:
#
#   wikipedia    → general encyclopedia background
#   wikibooks    → structured open textbooks  (great for teachers)
#   wikiversity  → learning resources and course notes
#   wiktionary   → word definitions, etymology, parts of speech
#   wikiquote    → verified quotations (for literature, RME)
#   wikinews     → news coverage of current affairs (for Social Studies)
# ---------------------------------------------------------------------------

WIKIS = {
    'wikipedia':   'https://en.wikipedia.org',
    'wikibooks':   'https://en.wikibooks.org',
    'wikiversity': 'https://en.wikiversity.org',
    'wiktionary':  'https://en.wiktionary.org',
    'wikiquote':   'https://en.wikiquote.org',
    'wikinews':    'https://en.wikinews.org',
}


def multi_wiki_search(query: str, wikis: list[str] | None = None, n: int = 3) -> list[dict[str, Any]]:
    """Search several wikis in parallel. Returns up to N hits per wiki.

    Each hit is {wiki, title, snippet, url}. Results are cached per unique
    (query, wiki) for 24 h so we respect the free MediaWiki endpoints.
    """
    wikis = wikis or list(WIKIS.keys())
    out = []
    for wiki_slug in wikis:
        if wiki_slug not in WIKIS:
            continue
        base = WIKIS[wiki_slug]
        key = _cache_key(f'multi_{wiki_slug}', query.lower())
        cached = cache.get(key)
        if cached is not None:
            out.extend(cached)
            continue
        try:
            r = requests.get(
                f'{base}/w/api.php',
                params={'action': 'query', 'list': 'search', 'srsearch': query,
                        'srlimit': n, 'format': 'json'},
                timeout=HTTP_TIMEOUT,
                headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
            )
            if r.status_code != 200:
                cache.set(key, [], CACHE_TTL_SHORT)
                continue
        except requests.RequestException as e:
            log.warning('multi-wiki search failed %s/%s: %s', wiki_slug, query, e)
            continue

        hits = (r.json().get('query', {}) or {}).get('search', [])
        wiki_results = [
            {
                'wiki':    wiki_slug,
                'title':   h.get('title', ''),
                'snippet': re.sub(r'<[^>]+>', '', h.get('snippet', ''))[:260],
                'url':     f'{base}/wiki/' + urllib.parse.quote(h.get('title', '').replace(' ', '_')),
            }
            for h in hits[:n]
        ]
        cache.set(key, wiki_results, CACHE_TTL_SHORT)
        out.extend(wiki_results)
    return out
