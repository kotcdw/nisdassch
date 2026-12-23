"""Free image search for SIONAI Lesson Notes — Wikimedia Commons + Openverse.

All sources here are completely free: no API keys, no accounts, no rate-limit
plans. Both services ask that we keep requests reasonable and cache responses,
which we do via Django's cache (Redis in prod, local-memory in dev) for 24 h.

Every image we return is CC-licensed with attribution preserved, so the
generated lesson notes are safe to distribute, print and share with students.
"""
from __future__ import annotations

import hashlib
import logging
import urllib.parse
from typing import Any

import requests
from django.core.cache import cache

log = logging.getLogger(__name__)

WIKI_API = 'https://commons.wikimedia.org/w/api.php'
OPENVERSE_API = 'https://api.openverse.org/v1/images/'
USER_AGENT = 'NISDAS-SMS/2.0 (Naylor International SDA School; https://nisdas.com; admissions@nisdas.edu.gh)'

CACHE_TTL = 60 * 60 * 24  # 24 hours
HTTP_TIMEOUT = 8          # seconds — fail fast if source is slow


def _cache_key(prefix: str, query: str, n: int) -> str:
    digest = hashlib.sha256(f'{prefix}:{query}:{n}'.encode()).hexdigest()[:16]
    return f'sionai:img:{prefix}:{digest}'


def _wikimedia_search(query: str, n: int = 4) -> list[dict[str, Any]]:
    """Search Wikimedia Commons for CC-licensed images matching the query."""
    params = {
        'action': 'query',
        'format': 'json',
        'generator': 'search',
        'gsrnamespace': 6,                         # File namespace
        'gsrsearch': f'filetype:bitmap {query}',   # photos + diagrams, not SVG
        'gsrlimit': max(n * 2, 8),                 # over-fetch, filter below
        'prop': 'imageinfo|info',
        'iiprop': 'url|size|mime|extmetadata',
        'iiurlwidth': 800,
    }
    try:
        r = requests.get(
            WIKI_API, params=params, timeout=HTTP_TIMEOUT,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
        )
        r.raise_for_status()
    except requests.RequestException as e:
        log.warning('wikimedia search failed for %r: %s', query, e)
        return []

    pages = (r.json() or {}).get('query', {}).get('pages', {})
    results = []
    for page in pages.values():
        info_list = page.get('imageinfo') or []
        if not info_list:
            continue
        info = info_list[0]
        mime = info.get('mime', '')
        if mime not in ('image/jpeg', 'image/png', 'image/webp'):
            continue
        meta = info.get('extmetadata', {}) or {}
        # Only accept CC or public-domain licensed images
        license_short = (meta.get('LicenseShortName', {}).get('value') or '').lower()
        if not any(tag in license_short for tag in ('cc', 'public', 'pd-')):
            continue
        results.append({
            'title': (page.get('title') or '').replace('File:', ''),
            'thumb_url': info.get('thumburl') or info.get('url'),
            'full_url': info.get('url'),
            'descriptionurl': info.get('descriptionurl'),
            'width': info.get('thumbwidth') or info.get('width'),
            'height': info.get('thumbheight') or info.get('height'),
            'license': meta.get('LicenseShortName', {}).get('value', 'CC'),
            'author': (meta.get('Artist', {}).get('value') or '').strip()[:140],
            'source': 'Wikimedia Commons',
        })
        if len(results) >= n:
            break
    return results


def _openverse_search(query: str, n: int = 4) -> list[dict[str, Any]]:
    """Search Openverse — aggregates CC content from Flickr, museums, gov."""
    params = {
        'q': query,
        'page_size': max(n * 2, 8),
        'license_type': 'all-cc',   # any Creative Commons licence
        'mature': 'false',
        'extension': 'jpg,png',
    }
    try:
        r = requests.get(
            OPENVERSE_API, params=params, timeout=HTTP_TIMEOUT,
            headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'},
        )
        if r.status_code != 200:
            return []
    except requests.RequestException as e:
        log.warning('openverse search failed for %r: %s', query, e)
        return []

    data = r.json() or {}
    results = []
    for item in (data.get('results') or []):
        results.append({
            'title': item.get('title') or query,
            'thumb_url': item.get('thumbnail') or item.get('url'),
            'full_url': item.get('url'),
            'descriptionurl': item.get('foreign_landing_url'),
            'width': item.get('width'),
            'height': item.get('height'),
            'license': (item.get('license') or 'cc').upper(),
            'author': (item.get('creator') or '')[:140],
            'source': (item.get('source') or 'Openverse').title(),
        })
        if len(results) >= n:
            break
    return results


def search_images(query: str, n: int = 4, level: str = '') -> list[dict[str, Any]]:
    """Return up to n free, CC-licensed images relevant to the query.

    level: optional school level ('KG', 'Primary', 'JHS', 'SHS') — used as an
    extra keyword to bias towards age-appropriate illustrations.

    Pulls from Wikimedia Commons first (the strongest match for science and
    history diagrams), then tops up from Openverse (better for photography and
    cultural images). Cached per unique query for 24 h.
    """
    query = (query or '').strip()
    if not query:
        return []

    enriched = f'{query} {level}'.strip() if level else query
    key = _cache_key('search', enriched, n)
    cached = cache.get(key)
    if cached is not None:
        return cached

    # First try Wikimedia — strongest for education
    results = _wikimedia_search(enriched, n)
    # Top up from Openverse if we didn't get enough
    if len(results) < n:
        results.extend(_openverse_search(enriched, n - len(results)))

    cache.set(key, results, CACHE_TTL)
    return results


def search_for_lesson(subject: str, strand: str, sub_strand: str = '',
                      indicator: str = '', level: str = '', n: int = 3) -> list[dict[str, Any]]:
    """Convenience — build a good image query from lesson metadata.

    Tries the most specific thing first (sub-strand + subject keyword), then
    falls back to broader queries. Returns the first N results across all
    attempts.
    """
    tries = []
    if sub_strand:
        tries.append(f'{sub_strand} {subject}')
    if indicator and len(indicator.split()) <= 10:
        tries.append(indicator)
    if strand:
        tries.append(f'{strand} {subject}')
    tries.append(f'{subject} illustration')

    seen_urls, out = set(), []
    for q in tries:
        for item in search_images(q, n=n, level=level):
            u = item.get('full_url')
            if u and u not in seen_urls:
                seen_urls.add(u)
                out.append(item)
            if len(out) >= n:
                return out
    return out
