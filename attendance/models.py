"""Daily class attendance — one session per class per day,
one record per student per session.
"""
from django.conf import settings as djsettings
from django.db import models
from django.utils import timezone


class Status(models.TextChoices):
    PRESENT  = 'P', 'Present'
    ABSENT   = 'A', 'Absent'
    LATE     = 'L', 'Late'
    EXCUSED  = 'E', 'Excused'


class Session(models.Model):
    """One class's register on one date."""
    school_class = models.ForeignKey('schoolsettings.SchoolClass',
                                     on_delete=models.CASCADE,
                                     related_name='attendance_sessions')
    term         = models.ForeignKey('schoolsettings.Term',
                                     on_delete=models.SET_NULL, null=True, blank=True)
    date         = models.DateField(default=timezone.now)
    taken_by     = models.ForeignKey(djsettings.AUTH_USER_MODEL,
                                     on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name='attendance_taken')
    notes        = models.CharField(max_length=240, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-date', 'school_class__name']
        constraints = [
            models.UniqueConstraint(fields=['school_class', 'date'],
                                    name='uniq_session_per_class_per_day'),
        ]
        indexes = [
            models.Index(fields=['date']),
            models.Index(fields=['school_class', 'date']),
        ]

    def __str__(self):
        return f'{self.school_class} · {self.date}'

    @property
    def totals(self):
        counts = {k: 0 for k, _ in Status.choices}
        for r in self.records.all():
            counts[r.status] = counts.get(r.status, 0) + 1
        counts['total'] = sum(counts.values())
        return counts

    @property
    def present_pct(self):
        t = self.totals
        if not t['total']:
            return 0
        here = t['P'] + t['L']
        return round(here * 100 / t['total'])


class Record(models.Model):
    session   = models.ForeignKey(Session, on_delete=models.CASCADE, related_name='records')
    student   = models.ForeignKey('students.Student', on_delete=models.CASCADE,
                                  related_name='attendance_records')
    status    = models.CharField(max_length=1, choices=Status.choices, default=Status.PRESENT)
    reason    = models.CharField(max_length=160, blank=True)
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['student__full_name']
        constraints = [
            models.UniqueConstraint(fields=['session', 'student'], name='uniq_record_per_session'),
        ]

    def __str__(self):
        return f'{self.student.full_name} · {self.get_status_display()} · {self.session.date}'

    @property
    def status_colour(self):
        return {'P': 'green', 'A': 'red', 'L': 'amber', 'E': 'blue'}.get(self.status, 'slate')
