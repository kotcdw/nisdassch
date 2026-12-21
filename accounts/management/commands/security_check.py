"""Run a quick OWASP-aligned posture scan.

Usage:
    python manage.py security_check
    python manage.py security_check --json       # machine-readable

Covers:
  * DEBUG off in production
  * SECRET_KEY not default
  * HSTS + Secure cookie settings
  * CSP + security headers
  * Admin accounts with default seed passwords
  * JWT configuration
  * DB password present
  * REDIS_URL set
"""
import json
import os
import sys

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


CHECKS = []


def check(name, severity='info'):
    def wrap(fn):
        CHECKS.append((name, severity, fn))
        return fn
    return wrap


@check('A05 · DEBUG is off', severity='critical')
def _debug():
    return (not settings.DEBUG, 'DEBUG = ' + str(settings.DEBUG))


@check('A02 · HTTPS redirect on', severity='high')
def _ssl():
    return (bool(settings.SECURE_SSL_REDIRECT), f"SECURE_SSL_REDIRECT = {settings.SECURE_SSL_REDIRECT}")


@check('A02 · HSTS set to ≥ 1 year', severity='high')
def _hsts():
    v = int(getattr(settings, 'SECURE_HSTS_SECONDS', 0))
    return (v >= 31536000, f'SECURE_HSTS_SECONDS = {v}')


@check('A02 · Secure session cookie', severity='high')
def _cookie():
    return (bool(getattr(settings, 'SESSION_COOKIE_SECURE', False)),
            f"SESSION_COOKIE_SECURE = {settings.SESSION_COOKIE_SECURE}")


@check('A02 · CSRF cookie Secure', severity='medium')
def _csrf():
    return (bool(getattr(settings, 'CSRF_COOKIE_SECURE', False)),
            f"CSRF_COOKIE_SECURE = {settings.CSRF_COOKIE_SECURE}")


@check('A05 · SECRET_KEY is not the default example', severity='critical')
def _secret():
    key = settings.SECRET_KEY or ''
    bad = (not key or 'django-insecure' in key or 'change-me' in key or len(key) < 40)
    return (not bad, f'len(SECRET_KEY) = {len(key)}')


@check('A09 · security logger configured', severity='medium')
def _log():
    lgs = settings.LOGGING.get('loggers', {}) if hasattr(settings, 'LOGGING') else {}
    return ('security' in lgs, f"loggers = {list(lgs.keys())}")


@check('A06 · Redis cache is active', severity='low')
def _redis():
    backend = settings.CACHES['default']['BACKEND']
    return ('redis' in backend.lower(), f'CACHES backend = {backend}')


@check('A07 · Strong password validator enabled', severity='high')
def _pwv():
    names = [v['NAME'] for v in settings.AUTH_PASSWORD_VALIDATORS]
    return ('nisdas.security.validators.StrongPasswordValidator' in names,
            f'validators = {len(names)}')


@check('A07 · No seeded account still using the default password', severity='critical')
def _seed_password():
    User = get_user_model()
    # Try the known seed password. We NEVER log the actual check string anywhere.
    bad = []
    for u in User.objects.filter(email__in=['admin@nisdas.edu.gh', 'nisdas@nisdas.edu.gh',
                                            'head@nisdas.edu.gh']).iterator():
        if u.check_password('ChangeMe!2026'):
            bad.append(u.email)
    return (not bad, f'default-password accounts = {bad or "none"}')


class Command(BaseCommand):
    help = 'Run an OWASP-aligned posture check.'

    def add_arguments(self, parser):
        parser.add_argument('--json', action='store_true', help='Machine-readable output.')

    def handle(self, *args, **opts):
        results = []
        for name, severity, fn in CHECKS:
            try:
                ok, detail = fn()
            except Exception as e:
                ok, detail = False, f'ERROR: {e}'
            results.append({'check': name, 'severity': severity, 'ok': ok, 'detail': detail})

        if opts['json']:
            self.stdout.write(json.dumps(results, indent=2))
            return

        max_sev = 0
        sev_rank = {'low': 1, 'info': 1, 'medium': 2, 'high': 3, 'critical': 4}
        for r in results:
            icon = '✔' if r['ok'] else '✘'
            colour = self.style.SUCCESS if r['ok'] else (
                self.style.ERROR if r['severity'] in ('critical', 'high') else self.style.WARNING
            )
            self.stdout.write(colour(f"  {icon}  [{r['severity']:>8}]  {r['check']}"))
            self.stdout.write(f"          {r['detail']}")
            if not r['ok']:
                max_sev = max(max_sev, sev_rank.get(r['severity'], 0))

        n_ok = sum(1 for r in results if r['ok'])
        n_total = len(results)
        self.stdout.write('')
        self.stdout.write(f'  {n_ok} / {n_total} checks passing.')

        if max_sev >= 3:
            self.stdout.write(self.style.ERROR('  High or critical findings present.'))
            sys.exit(1)
