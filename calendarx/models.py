from django.db import models
from django.conf import settings
from schoolsettings.models import SchoolClass


EVENT_TYPE_CHOICES = [
    ('academic', 'Academic'),
    ('holiday',  'Holiday'),
    ('exam',     'Exam'),
    ('sports',   'Sports'),
    ('pta',      'PTA / Meeting'),
    ('trip',     'School trip'),
    ('event',    'General event'),
    ('other',    'Other'),
]

TYPE_COLOURS = {
    'academic': '#6366f1', 'holiday': '#10b981', 'exam': '#ef4444',
    'sports': '#f59e0b', 'pta': '#8b5cf6', 'trip': '#06b6d4',
    'event': '#ec4899', 'other': '#64748b',
}


class Event(models.Model):
    title = models.CharField(max_length=180)
    event_type = models.CharField(max_length=20, choices=EVENT_TYPE_CHOICES, default='event')
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True, help_text='Leave blank for one-day events.')
    all_day = models.BooleanField(default=True)
    start_time = models.TimeField(null=True, blank=True)
    end_time = models.TimeField(null=True, blank=True)
    location = models.CharField(max_length=140, blank=True)
    description = models.TextField(blank=True)
    target_classes = models.ManyToManyField(
        SchoolClass, blank=True, related_name='events',
        help_text='Leave empty for a school-wide event.')
    is_published = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['start_date', 'start_time', 'title']
        indexes = [models.Index(fields=['start_date', 'end_date'])]

    def __str__(self):
        return self.title

    @property
    def colour(self):
        return TYPE_COLOURS.get(self.event_type, '#64748b')

    @property
    def effective_end(self):
        return self.end_date or self.start_date

    @property
    def is_multiday(self):
        return self.end_date and self.end_date != self.start_date

    @property
    def duration_days(self):
        return (self.effective_end - self.start_date).days + 1
