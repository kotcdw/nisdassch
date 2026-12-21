"""Opt-in SMS alert subscribers for announcements.

A guardian (or anyone with a phone) subscribes on the public Notice Board.
They verify the phone with an OTP, then receive SMS for announcements that
are published AND either pinned or categorised 'urgent'.

Opt-out is one tap via a unique token in every alert SMS.
"""
import secrets
from django.db import models
from django.utils import timezone


def _new_token():
    return secrets.token_urlsafe(24)


class AlertSubscriber(models.Model):
    phone        = models.CharField(max_length=24, unique=True, db_index=True,
                                    help_text='E.164 format (+233…)')
    label        = models.CharField(max_length=80, blank=True,
                                    help_text='Optional name or label the subscriber supplied.')
    is_verified  = models.BooleanField(default=False)
    is_active    = models.BooleanField(default=True)
    opt_out_token = models.CharField(max_length=48, default=_new_token, unique=True, db_index=True)

    subscribed_at = models.DateTimeField(default=timezone.now)
    verified_at   = models.DateTimeField(blank=True, null=True)
    unsubscribed_at = models.DateTimeField(blank=True, null=True)
    last_sent_at    = models.DateTimeField(blank=True, null=True)
    source_ip     = models.GenericIPAddressField(blank=True, null=True)

    class Meta:
        verbose_name = 'Alert subscriber'
        verbose_name_plural = 'Alert subscribers'
        ordering = ['-subscribed_at']

    def __str__(self):
        return f'{self.phone}{" ✓" if self.is_verified else ""}'
