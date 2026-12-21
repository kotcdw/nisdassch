from django.db import models
from django.conf import settings
from django.utils import timezone


EMP_STATUS = [
    ('active','Active'),
    ('leave', 'On leave'),
    ('exited','Exited'),
]


class Department(models.Model):
    name = models.CharField(max_length=80, unique=True)
    head = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                             null=True, blank=True, related_name='leads_departments')
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ['name']
    def __str__(self):
        return self.name


class StaffProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='staff_profile')
    staff_no = models.CharField(max_length=30, unique=True, blank=True)
    campus = models.ForeignKey('schoolsettings.Campus', on_delete=models.SET_NULL, null=True, blank=True, related_name='staff')
    department = models.ForeignKey(Department, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='staff')
    job_title = models.CharField(max_length=120, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    date_joined = models.DateField(null=True, blank=True)
    emergency_contact = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=240, blank=True)
    status = models.CharField(max_length=20, choices=EMP_STATUS, default='active')
    monthly_salary = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    bank_name = models.CharField(max_length=80, blank=True)
    bank_account = models.CharField(max_length=40, blank=True)
    ssnit_number = models.CharField(max_length=40, blank=True)
    tin_number = models.CharField(max_length=40, blank=True)
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['user__full_name']

    def __str__(self):
        return f'{self.user.full_name} ({self.staff_no})'

    def save(self, *args, **kwargs):
        if not self.staff_no:
            last = StaffProfile.objects.order_by('-id').first()
            n = 1
            if last and last.staff_no and last.staff_no.startswith('STF-'):
                try: n = int(last.staff_no.split('-')[1]) + 1
                except Exception: pass
            self.staff_no = f'STF-{n:04d}'
        super().save(*args, **kwargs)


LEAVE_TYPE = [
    ('annual','Annual'),
    ('sick','Sick'),
    ('maternity','Maternity'),
    ('paternity','Paternity'),
    ('study','Study'),
    ('bereavement','Bereavement'),
    ('other','Other'),
]

LEAVE_STATUS = [
    ('pending','Pending'),
    ('approved','Approved'),
    ('rejected','Rejected'),
    ('cancelled','Cancelled'),
]


class LeaveRequest(models.Model):
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='leave_requests')
    leave_type = models.CharField(max_length=20, choices=LEAVE_TYPE, default='annual')
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=LEAVE_STATUS, default='pending')
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='leave_decisions')
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.staff} · {self.get_leave_type_display()} ({self.start_date}–{self.end_date})'

    @property
    def status_colour(self):
        return {'pending':'#f59e0b','approved':'#10b981','rejected':'#ef4444','cancelled':'#64748b'}.get(self.status,'#64748b')

    @property
    def days(self):
        return (self.end_date - self.start_date).days + 1


class PayrollRun(models.Model):
    month = models.PositiveSmallIntegerField()
    year = models.PositiveSmallIntegerField()
    processed_at = models.DateTimeField(default=timezone.now)
    processed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    total_gross = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_ssnit = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_paye = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_net = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total_employer_ssnit = models.DecimalField(max_digits=12, decimal_places=2, default=0,
                                               help_text='Employer SSNIT share (13% of basic).')

    class Meta:
        ordering = ['-year','-month']
        constraints = [models.UniqueConstraint(fields=['month','year'], name='uniq_payroll_month_year')]

    def __str__(self):
        return f'{self.year}-{self.month:02d}'


class Payslip(models.Model):
    run = models.ForeignKey(PayrollRun, on_delete=models.CASCADE, related_name='payslips')
    staff = models.ForeignKey(StaffProfile, on_delete=models.CASCADE, related_name='payslips')
    gross = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    ssnit = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    paye = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    net = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    # Employer share and how the 18.5% total SSNIT contribution is split.
    employer_ssnit = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tier1 = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                help_text='Tier 1 (13.5% of basic), paid to SSNIT.')
    tier2 = models.DecimalField(max_digits=10, decimal_places=2, default=0,
                                help_text='Tier 2 (5% of basic), paid to the occupational pension trustee.')
    emailed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['staff__user__full_name']
        constraints = [models.UniqueConstraint(fields=['run', 'staff'], name='uniq_payslip_per_run')]

    def __str__(self):
        return f'{self.staff} · {self.run}'
