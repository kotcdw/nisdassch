from django.db import models
from django.conf import settings
from django.utils import timezone

ENQUIRY_STATUS = [
    ('new',          'New'),
    ('contacted',    'Contacted'),
    ('assessment',   'Assessment scheduled'),
    ('offered',      'Offer made'),
    ('enrolled',     'Enrolled'),
    ('declined',     'Declined'),
    ('closed',       'Closed'),
]

VISIT_PURPOSE = [
    ('tour',    'School tour'),
    ('meet',    'Meeting with staff'),
    ('delivery','Delivery'),
    ('visit',   'Visiting student'),
    ('other',   'Other'),
]


class Enquiry(models.Model):
    student_name = models.CharField(max_length=140)
    parent_name  = models.CharField(max_length=140)
    phone        = models.CharField(max_length=20)
    email        = models.EmailField(blank=True)
    # Expanded fields (match Cognito School Admission Form, Ghana-adapted)
    student_email    = models.EmailField(blank=True)
    student_phone    = models.CharField(max_length=20, blank=True)
    date_of_birth    = models.DateField(null=True, blank=True)
    sex              = models.CharField(max_length=10, blank=True)
    current_class    = models.CharField(max_length=40, blank=True,
                                        help_text='Class the pupil is in now')
    previous_school  = models.CharField(max_length=140, blank=True)
    # Residential address (Ghana)
    address_line1    = models.CharField(max_length=160, blank=True)
    address_line2    = models.CharField(max_length=160, blank=True)
    town_city        = models.CharField(max_length=80, blank=True)
    region           = models.CharField(max_length=40, blank=True,
                                        help_text='Ghana region')
    ghana_post       = models.CharField(max_length=20, blank=True,
                                        help_text='GhanaPost GPS digital address')
    # Primary guardian
    parent_relationship = models.CharField(max_length=40, blank=True)
    parent_address_line1 = models.CharField(max_length=160, blank=True)
    parent_town_city     = models.CharField(max_length=80, blank=True)
    parent_region        = models.CharField(max_length=40, blank=True)
    # Secondary guardian (optional)
    parent2_name         = models.CharField(max_length=140, blank=True)
    parent2_relationship = models.CharField(max_length=40, blank=True)
    parent2_phone        = models.CharField(max_length=20, blank=True)
    parent2_email        = models.EmailField(blank=True)
    desired_class = models.CharField(max_length=40, blank=True, help_text='e.g. JHS 1')
    source       = models.CharField(max_length=60, blank=True,
                                    help_text='Walk-in / Phone / WhatsApp / Facebook / Referral')
    status       = models.CharField(max_length=20, choices=ENQUIRY_STATUS, default='new')
    notes        = models.TextField(blank=True)
    assigned_to  = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='enquiries')
    student      = models.ForeignKey(
        'students.Student', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='admission_enquiries',
        help_text='Student record created when this enquiry is enrolled.')
    screening_date = models.DateTimeField(null=True, blank=True)
    offer_sent_at = models.DateTimeField(null=True, blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'Enquiries'

    def __str__(self):
        return f'{self.student_name} · {self.get_status_display()}'

    @property
    def status_colour(self):
        return {'new':'#6366f1','contacted':'#f59e0b','assessment':'#06b6d4','offered':'#8b5cf6',
                'enrolled':'#10b981','declined':'#ef4444','closed':'#64748b'}.get(self.status,'#64748b')


class EnquiryDocument(models.Model):
    enquiry = models.ForeignKey(Enquiry, on_delete=models.CASCADE, related_name='documents')
    title = models.CharField(max_length=120)
    file = models.FileField(upload_to='admissions/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f'{self.title} · {self.enquiry}'


class VisitorLog(models.Model):
    name = models.CharField(max_length=120)
    purpose = models.CharField(max_length=20, choices=VISIT_PURPOSE, default='other')
    phone = models.CharField(max_length=20, blank=True)
    host_name = models.CharField(max_length=120, blank=True, help_text='Who they came to see')
    arrived_at = models.DateTimeField(default=timezone.now)
    departed_at = models.DateTimeField(null=True, blank=True)
    notes = models.CharField(max_length=240, blank=True)
    signed_in_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        ordering = ['-arrived_at']

    def __str__(self):
        return f'{self.name} · {self.arrived_at:%Y-%m-%d %H:%M}'
