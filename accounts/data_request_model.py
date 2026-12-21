"""Data-subject request model under Act 843 §33–39.

Captured from the public Privacy page. The DPO sees these in admin and
replies within 40 days as the law requires.
"""
from django.db import models
from django.utils import timezone


class DataSubjectRequest(models.Model):
    class Kind(models.TextChoices):
        ACCESS      = 'access',      'Right of access'
        CORRECTION  = 'correction',  'Right of correction'
        DELETION    = 'deletion',    'Right of deletion'
        OBJECTION   = 'objection',   'Right to object'
        WITHDRAW    = 'withdraw',    'Withdraw consent'

    class Status(models.TextChoices):
        NEW         = 'new',         'New'
        IN_PROGRESS = 'in_progress', 'In progress'
        RESOLVED    = 'resolved',    'Resolved'
        REJECTED    = 'rejected',    'Rejected'

    kind      = models.CharField(max_length=20, choices=Kind.choices)
    full_name = models.CharField(max_length=160)
    relation  = models.CharField(max_length=120, blank=True)
    email     = models.EmailField(blank=True)
    phone     = models.CharField(max_length=24, blank=True)
    detail    = models.TextField(blank=True, max_length=2000)

    # Metadata
    received_at = models.DateTimeField(default=timezone.now)
    source_ip   = models.GenericIPAddressField(blank=True, null=True)
    status      = models.CharField(max_length=16, choices=Status.choices, default=Status.NEW)
    notes       = models.TextField(blank=True,
        help_text='Internal notes by the DPO about how this request was handled.')
    responded_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = 'Data-subject request'
        verbose_name_plural = 'Data-subject requests'
        ordering = ['-received_at']
        indexes = [models.Index(fields=['status', '-received_at'])]

    def __str__(self):
        return f'{self.get_kind_display()} · {self.full_name} · {self.received_at:%Y-%m-%d}'

    @property
    def due_date(self):
        """Act 843 §35 — response within 40 days."""
        from datetime import timedelta
        return self.received_at + timedelta(days=40)
