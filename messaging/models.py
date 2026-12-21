from django.db import models
from django.conf import settings
from django.utils import timezone


class SmsTemplate(models.Model):
    name = models.CharField(max_length=80, unique=True)
    body = models.TextField(help_text='Placeholders: {student_name}, {class_name}, {balance}, {school_name}, {date}')
    description = models.CharField(max_length=160, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


CAMPAIGN_STATUS = [
    ('draft', 'Draft'),
    ('sending', 'Sending'),
    ('sent', 'Sent'),
    ('failed', 'Failed'),
]

RECIPIENT_SCOPE = [
    ('all_parents',    'All parents'),
    ('all_staff',      'All staff'),
    ('one_class',      'One class (parents)'),
    ('overdue_fees',   'Parents of students with overdue fees'),
    ('custom_phones',  'Custom phone list'),
]


class SmsCampaign(models.Model):
    name = models.CharField(max_length=120)
    template = models.ForeignKey(SmsTemplate, on_delete=models.SET_NULL, null=True, blank=True)
    body = models.TextField(help_text='Final text sent — supports placeholders.')
    scope = models.CharField(max_length=30, choices=RECIPIENT_SCOPE, default='all_parents')
    scope_param = models.CharField(max_length=80, blank=True,
                                   help_text='For one_class: the class id. For custom_phones: comma-separated numbers.')
    status = models.CharField(max_length=20, choices=CAMPAIGN_STATUS, default='draft')
    recipient_count = models.PositiveIntegerField(default=0)
    sent_count = models.PositiveIntegerField(default=0)
    failed_count = models.PositiveIntegerField(default=0)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.name

    @property
    def status_colour(self):
        return {'draft':'#64748b','sending':'#f59e0b','sent':'#10b981','failed':'#ef4444'}.get(self.status,'#64748b')


SMS_STATUS = [
    ('queued', 'Queued'),
    ('sent', 'Sent'),
    ('delivered', 'Delivered'),
    ('failed', 'Failed'),
]


class EmailLog(models.Model):
    to_email = models.CharField(max_length=500)
    subject = models.CharField(max_length=200)
    body = models.TextField(blank=True)
    kind = models.CharField(max_length=30, default='general', db_index=True)
    status = models.CharField(max_length=20, default='queued')
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.to_email} · {self.subject}'


class Notification(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='notifications', null=True, blank=True)
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE,
                                related_name='notifications', null=True, blank=True)
    title = models.CharField(max_length=160)
    body = models.TextField(blank=True)
    kind = models.CharField(max_length=30, default='general', db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def get_kind_display(self):
        return self.kind.replace('_', ' ').capitalize()


class PushSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='push_subscriptions')
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=300)
    auth = models.CharField(max_length=300)
    user_agent = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    failure_count = models.PositiveSmallIntegerField(default=0)
    last_success_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.user.email} · {self.endpoint[:50]}'


class VapidKey(models.Model):
    public_key = models.CharField(max_length=300)
    private_key = models.CharField(max_length=300)
    subject = models.CharField(max_length=200, default='mailto:admin@nisdas.local')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'VAPID key {self.pk} · {self.public_key[:16]}…'


class SmsMessage(models.Model):
    campaign = models.ForeignKey(SmsCampaign, on_delete=models.CASCADE,
                                 related_name='messages', null=True, blank=True)
    phone = models.CharField(max_length=20)
    recipient_name = models.CharField(max_length=140, blank=True)
    body = models.TextField()
    status = models.CharField(max_length=20, choices=SMS_STATUS, default='queued')
    provider_id = models.CharField(max_length=60, blank=True)
    provider_response = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.phone} · {self.status}'

    @property
    def status_colour(self):
        return {'queued':'#64748b','sent':'#6366f1','delivered':'#10b981','failed':'#ef4444'}.get(self.status,'#64748b')
