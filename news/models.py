from django.db import models
from django.conf import settings
from django.utils import timezone
from schoolsettings.models import SchoolClass


STATUS_CHOICES = [
    ('draft',     'Draft'),
    ('published', 'Published'),
    ('archived',  'Archived'),
]

VISIBILITY_CHOICES = [
    ('all',      'Everyone'),
    ('staff',    'Staff only'),
    ('parents',  'Parents & students'),
    ('guardians', 'Parents only'),
    ('students', 'Students only'),
    ('class',    'Specific class(es)'),
]

# Which visibility values each family role may read (plus their own classes).
FAMILY_VISIBILITY = {
    'parent':  ['all', 'parents', 'guardians'],
    'student': ['all', 'parents', 'students'],
}

CATEGORY_CHOICES = [
    ('general',    'General'),
    ('academic',   'Academic'),
    ('event',      'Event'),
    ('holiday',    'Holiday'),
    ('sports',     'Sports'),
    ('fees',       'Fees & payments'),
    ('pta',        'PTA'),
    ('urgent',     'Urgent'),
]

CATEGORY_COLOURS = {
    'general':  '#64748b',
    'academic': '#6366f1',
    'event':    '#ec4899',
    'holiday':  '#10b981',
    'sports':   '#f59e0b',
    'fees':     '#06b6d4',
    'pta':      '#8b5cf6',
    'urgent':   '#ef4444',
}


class Announcement(models.Model):
    title       = models.CharField(max_length=180)
    slug        = models.SlugField(max_length=200, blank=True)
    category    = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default='general')
    body        = models.TextField(help_text='Plain text / markdown-ish; whitespace preserved on display.')
    summary     = models.CharField(max_length=240, blank=True,
                                   help_text='Short teaser for list views (auto-filled from body).')
    visibility  = models.CharField(max_length=20, choices=VISIBILITY_CHOICES, default='all')
    target_classes = models.ManyToManyField(
        SchoolClass, blank=True, related_name='announcements',
        help_text='Only used when visibility is "Specific class(es)".')
    cover_image = models.ImageField(upload_to='news/', blank=True, null=True)
    author      = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='announcements')
    status      = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    is_pinned   = models.BooleanField(default=False)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at   = models.DateTimeField(null=True, blank=True,
                                        help_text='Optional auto-archive date.')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_pinned', '-published_at', '-created_at']
        indexes = [
            models.Index(fields=['status', '-published_at']),
            models.Index(fields=['category']),
        ]

    def __str__(self):
        return self.title

    @property
    def category_colour(self):
        return CATEGORY_COLOURS.get(self.category, '#64748b')

    @property
    def status_colour(self):
        return {'draft': '#64748b', 'published': '#10b981', 'archived': '#94a3b8'}.get(self.status, '#64748b')

    @property
    def is_live(self):
        return self.status == 'published' and self.published_at and self.published_at <= timezone.now()

    def save(self, *args, **kwargs):
        if not self.summary and self.body:
            self.summary = (self.body[:200] + '…') if len(self.body) > 200 else self.body
        # Auto-set published_at when status flips to published
        if self.status == 'published' and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


# SMS alert subscribers live here so Django registers them with the news app.
from news.alert_subscribers import AlertSubscriber  # noqa: F401,E402
