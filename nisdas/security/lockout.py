"""OWASP A07 / A09 — track failed login attempts and lock the account for 30 min
after 5 consecutive failures. Reset on successful login.

Backed by Django's cache (Redis in prod). Keys never contain the raw password.

DEV BYPASS: when DEBUG=True the lockout never engages. This keeps local sign-in
forgiving (no 30-minute waits while testing) while production (DEBUG=False)
still enforces the OWASP-recommended 5-fail / 30-min lockout. Controlled by
settings.LOCKOUT_ENFORCED, which defaults to `not DEBUG` in settings.py.
"""
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone


LOCKOUT_THRESHOLD = 5
LOCKOUT_WINDOW = 60 * 30     # 30 minutes
FAIL_TTL = 60 * 60           # 1 hour rolling window for the counter


def _enforced() -> bool:
    # Default: enforced unless DEBUG. Can be overridden via settings.LOCKOUT_ENFORCED.
    return bool(getattr(settings, 'LOCKOUT_ENFORCED', not settings.DEBUG))


def _key(ident: str) -> str:
    return f'lockout:{(ident or "").strip().lower()}'


def is_locked(ident: str) -> bool:
    if not _enforced():
        return False
    data = cache.get(_key(ident))
    if not data:
        return False
    if data.get('locked_until'):
        return data['locked_until'] > timezone.now().timestamp()
    return False


def record_failure(ident: str) -> dict:
    """Return the new state: {'count', 'locked_until', 'remaining'}."""
    if not _enforced():
        return {'count': 0, 'locked_until': 0, 'remaining': LOCKOUT_THRESHOLD}
    k = _key(ident)
    data = cache.get(k) or {'count': 0, 'locked_until': 0}
    data['count'] = int(data.get('count', 0)) + 1
    if data['count'] >= LOCKOUT_THRESHOLD:
        data['locked_until'] = int(timezone.now().timestamp()) + LOCKOUT_WINDOW
    cache.set(k, data, FAIL_TTL)
    return {
        'count': data['count'],
        'locked_until': data['locked_until'],
        'remaining': max(0, LOCKOUT_THRESHOLD - data['count']),
    }


def record_success(ident: str):
    cache.delete(_key(ident))


def seconds_until_unlock(ident: str) -> int:
    if not _enforced():
        return 0
    data = cache.get(_key(ident)) or {}
    if not data.get('locked_until'):
        return 0
    return max(0, int(data['locked_until'] - timezone.now().timestamp()))
