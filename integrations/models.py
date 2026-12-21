"""External integrations — GES, WAEC, GRA, SSNIT, banks and payment gateways."""
from django.conf import settings
from django.db import models


class Integration(models.Model):
    class Status(models.TextChoices):
        NOT_CONFIGURED = 'not_configured', 'Not configured'
        SANDBOX = 'sandbox', 'Sandbox'
        CONNECTED = 'connected', 'Connected'
        ERROR = 'error', 'Error'

    key = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    base_url = models.URLField(blank=True)
    api_key = models.CharField(max_length=240, blank=True)
    client_id = models.CharField(max_length=120, blank=True)
    client_secret = models.CharField(max_length=240, blank=True)
    mode = models.CharField(max_length=10, default='sandbox')
    enabled = models.BooleanField(default=False)
    settings = models.JSONField(default=dict, blank=True)
    last_test_at = models.DateTimeField(null=True, blank=True)
    last_test_ok = models.BooleanField(null=True, blank=True)
    last_test_message = models.CharField(max_length=400, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def status(self):
        if not self.enabled or not self.base_url:
            return self.Status.NOT_CONFIGURED
        if self.last_test_ok is False:
            return self.Status.ERROR
        return self.Status.CONNECTED if self.mode == 'live' else self.Status.SANDBOX


class IntegrationSubmission(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        SENT = 'sent', 'Sent'
        FAILED = 'failed', 'Failed'
        SIMULATED = 'simulated', 'Simulated'

    integration = models.ForeignKey(Integration, on_delete=models.CASCADE, related_name='submissions')
    reference = models.CharField(max_length=80, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    response = models.JSONField(default=dict, blank=True)
    error = models.CharField(max_length=500, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.reference} · {self.status}'


class BankStatementImport(models.Model):
    class Status(models.TextChoices):
        IMPORTED = 'imported', 'Imported'
        FAILED = 'failed', 'Failed'

    bank_name = models.CharField(max_length=120)
    filename = models.CharField(max_length=200, blank=True)
    rows_total = models.PositiveIntegerField(default=0)
    rows_matched = models.PositiveIntegerField(default=0)
    rows_unmatched = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IMPORTED)
    error = models.CharField(max_length=500, blank=True)
    imported_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.bank_name} · {self.filename}'


class BankStatementLine(models.Model):
    statement = models.ForeignKey(BankStatementImport, on_delete=models.CASCADE, related_name='lines')
    line_no = models.PositiveIntegerField(default=0)
    date = models.CharField(max_length=40, blank=True)
    reference = models.CharField(max_length=120, blank=True)
    narration = models.CharField(max_length=240, blank=True)
    amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    matched_payment = models.ForeignKey('billing.Payment', on_delete=models.SET_NULL, null=True, blank=True)
    matched_invoice = models.ForeignKey('billing.Invoice', on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['line_no']

    def __str__(self):
        return f'{self.reference} · {self.amount}'
