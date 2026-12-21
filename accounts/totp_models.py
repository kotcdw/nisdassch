"""OWASP A07 — TOTP 2FA.

A user has at most one TotpDevice. It's considered "confirmed" after the
user enters a correct code at enrollment. Recovery codes are stored as
SHA-256 hashes (single-use).
"""
import hashlib
import secrets

from django.conf import settings
from django.db import models
from django.utils import timezone


def _hash_code(raw: str) -> str:
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def _new_recovery_code() -> str:
    """Return a 10-char dash-separated recovery code: XXXXX-XXXXX."""
    alphabet = '23456789ABCDEFGHJKLMNPQRSTUVWXYZ'   # removes look-alike chars
    chunk = lambda: ''.join(secrets.choice(alphabet) for _ in range(5))
    return f'{chunk()}-{chunk()}'


class TotpDevice(models.Model):
    user       = models.OneToOneField(settings.AUTH_USER_MODEL,
                                      on_delete=models.CASCADE, related_name='totp')
    secret     = models.CharField(max_length=64,
                                  help_text='Base32-encoded TOTP shared secret.')
    confirmed  = models.BooleanField(default=False,
                                     help_text='True once the user enters a valid code.')
    issuer     = models.CharField(max_length=64, default='NISDAS')
    created_at = models.DateTimeField(default=timezone.now)
    confirmed_at = models.DateTimeField(blank=True, null=True)
    last_used_at = models.DateTimeField(blank=True, null=True)

    # Recovery codes — hashed, comma-separated. Each is single-use; consumed
    # codes are removed from this list on successful use.
    recovery_codes = models.TextField(blank=True, default='',
                                      help_text='Comma-separated SHA-256 hashes of unused codes.')

    class Meta:
        verbose_name = '2FA device'

    def __str__(self):
        return f'TOTP for {self.user.email}{" ✓" if self.confirmed else " (pending)"}'

    def generate_recovery_codes(self):
        """Return 10 fresh plaintext codes and store their hashes."""
        plain = [_new_recovery_code() for _ in range(10)]
        self.recovery_codes = ','.join(_hash_code(c) for c in plain)
        return plain

    def consume_recovery_code(self, raw: str) -> bool:
        """If raw matches an unused code, remove it and return True."""
        if not raw:
            return False
        h = _hash_code(raw.strip().upper())
        hashes = [x for x in self.recovery_codes.split(',') if x]
        if h not in hashes:
            return False
        hashes.remove(h)
        self.recovery_codes = ','.join(hashes)
        return True
