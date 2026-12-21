"""Student records + guardian/parent contacts.

Students sit inside a Programme and a Class (from the schoolsettings app).
Each student has one admission number and one record; parents/guardians
are separate rows attached to the student.
"""
from django.db import models
from django.utils import timezone
from schoolsettings.models import SchoolClass, Program


class Gender(models.TextChoices):
    MALE   = 'M', 'Male'
    FEMALE = 'F', 'Female'


class AdmissionStage(models.TextChoices):
    ENQUIRY   = 'enquiry',   'Enquiry'
    APPLIED   = 'applied',   'Applied'
    ADMITTED  = 'admitted',  'Admitted'
    ENROLLED  = 'enrolled',  'Enrolled'
    WITHDRAWN = 'withdrawn', 'Withdrawn'
    GRADUATED = 'graduated', 'Graduated'


class Student(models.Model):
    admission_no   = models.CharField(max_length=24, unique=True)
    full_name      = models.CharField(max_length=160)
    date_of_birth  = models.DateField(blank=True, null=True)
    gender         = models.CharField(max_length=1, choices=Gender.choices, default=Gender.MALE)
    photo          = models.ImageField(upload_to='students/', blank=True, null=True)

    school_class   = models.ForeignKey(SchoolClass, on_delete=models.SET_NULL,
                                       null=True, blank=True, related_name='students')
    campus         = models.ForeignKey('schoolsettings.Campus', on_delete=models.SET_NULL, null=True, blank=True, related_name='students')
    admission_date = models.DateField(default=timezone.localdate)
    stage          = models.CharField(max_length=10, choices=AdmissionStage.choices,
                                      default=AdmissionStage.ENROLLED)
    is_active      = models.BooleanField(default=True)

    blood_group    = models.CharField(max_length=4, blank=True,
                                      help_text='e.g. O+, A-, B+')
    allergies      = models.CharField(max_length=240, blank=True)

    fee_category   = models.CharField(max_length=24, default='Standard')
    notes          = models.TextField(blank=True)

    # ── Fuller profile (Ghana) ──
    home_address   = models.CharField(max_length=240, blank=True)
    hometown       = models.CharField(max_length=80, blank=True)
    region         = models.CharField(max_length=40, blank=True, help_text='Region of origin, e.g. Ashanti')
    nationality    = models.CharField(max_length=60, blank=True, default='Ghanaian')
    religion       = models.CharField(max_length=60, blank=True)
    previous_school = models.CharField(max_length=160, blank=True)
    ghana_card_no  = models.CharField(max_length=24, blank=True, help_text='Ghana Card (NIA) number, e.g. GHA-123456789-0')
    nhis_no        = models.CharField(max_length=24, blank=True, help_text='National Health Insurance number')
    medical_conditions = models.CharField(max_length=240, blank=True,
                                          help_text='e.g. asthma, sickle cell; shown to staff who need it')
    emergency_contact_name  = models.CharField(max_length=160, blank=True)
    emergency_contact_phone = models.CharField(max_length=24, blank=True)
    emergency_contact_relation = models.CharField(max_length=40, blank=True)

    # ── Leaving the school ──
    leaving_date   = models.DateField(blank=True, null=True)
    leaving_reason = models.CharField(max_length=160, blank=True)

    created_at     = models.DateTimeField(auto_now_add=True)
    updated_at     = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['full_name']
        indexes = [
            models.Index(fields=['admission_no']),
            models.Index(fields=['full_name']),
        ]

    def __str__(self):
        return f'{self.admission_no} · {self.full_name}'

    @property
    def initials(self):
        parts = self.full_name.split()
        if not parts:
            return 'S'
        if len(parts) == 1:
            return parts[0][:2].upper()
        return (parts[0][0] + parts[-1][0]).upper()

    @property
    def programme(self):
        return self.school_class.program if self.school_class else None

    @property
    def stage_colour(self):
        return {
            'enquiry':   'slate',
            'applied':   'amber',
            'admitted':  'blue',
            'enrolled':  'green',
            'withdrawn': 'red',
            'graduated': 'purple',
        }.get(self.stage, 'slate')


class Guardian(models.Model):
    class Relationship(models.TextChoices):
        FATHER   = 'father',   'Father'
        MOTHER   = 'mother',   'Mother'
        GUARDIAN = 'guardian', 'Guardian'
        OTHER    = 'other',    'Other'

    student      = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='guardians')
    name         = models.CharField(max_length=160)
    relationship = models.CharField(max_length=10, choices=Relationship.choices, default=Relationship.GUARDIAN)
    phone        = models.CharField(max_length=24, blank=True)
    email        = models.EmailField(blank=True)
    occupation   = models.CharField(max_length=120, blank=True)
    address      = models.CharField(max_length=240, blank=True)
    is_primary   = models.BooleanField(default=False)

    class Meta:
        ordering = ['-is_primary', 'name']

    def __str__(self):
        return f'{self.name} ({self.get_relationship_display()})'


def student_document_path(instance, filename):
    """Keep a pupil's papers together, under their own folder."""
    safe = ''.join(c if (c.isalnum() or c in ' ._-') else '-' for c in filename)[-120:]
    return f'student-documents/{instance.student_id}/{safe}'


class StudentDocument(models.Model):
    """A paper attached to a pupil's record — birth certificate, a
    previous school's report, a photograph, a medical note.

    The file is kept as uploaded. ``extracted_text`` holds whatever
    could be read out of it, so a document can be searched later
    without opening it; it is never used to change the pupil's record
    on its own.
    """
    class Kind(models.TextChoices):
        BIRTH_CERT  = 'birth_cert',  'Birth certificate'
        PREV_REPORT = 'prev_report', 'Previous school report'
        PHOTO       = 'photo',       'Passport photograph'
        TRANSFER    = 'transfer',    'Transfer / testimonial letter'
        MEDICAL     = 'medical',     'Medical note'
        GUARDIAN_ID = 'guardian_id', 'Guardian identification'
        OTHER       = 'other',       'Other'

    student     = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='documents')
    kind        = models.CharField(max_length=16, choices=Kind.choices, default=Kind.OTHER)
    title       = models.CharField(max_length=160, blank=True)
    file        = models.FileField(upload_to=student_document_path)
    content_type = models.CharField(max_length=100, blank=True)
    size_bytes  = models.PositiveIntegerField(default=0)
    notes       = models.CharField(max_length=255, blank=True)
    extracted_text = models.TextField(blank=True)
    uploaded_by = models.ForeignKey(
        'accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='student_documents')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']
        indexes = [models.Index(fields=['student', 'kind'])]

    def __str__(self):
        return f'{self.get_kind_display()} — {self.student.full_name}'

    @property
    def display_name(self):
        return self.title or (self.file.name.rsplit('/', 1)[-1] if self.file else self.get_kind_display())


class ClassHistory(models.Model):
    """One line per pupil per year: which class they sat in and what
    happened at the end (promoted, repeated, graduated, withdrawn).

    Written by the year-end rollover, so a pupil's path through the
    school can be read back long after they have moved on.
    """
    class Outcome(models.TextChoices):
        PROMOTED  = 'promoted',  'Promoted'
        REPEATED  = 'repeated',  'Repeated'
        GRADUATED = 'graduated', 'Completed / graduated'
        WITHDRAWN = 'withdrawn', 'Withdrawn'
        MOVED     = 'moved',     'Moved class'

    student       = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='class_history')
    academic_year = models.ForeignKey('schoolsettings.AcademicYear', on_delete=models.SET_NULL,
                                      null=True, blank=True, related_name='class_history')
    school_class  = models.ForeignKey(SchoolClass, on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='history')
    class_name    = models.CharField(max_length=60, blank=True, help_text='Kept even if the class is later renamed or removed')
    year_name     = models.CharField(max_length=24, blank=True)
    outcome       = models.CharField(max_length=10, choices=Outcome.choices)
    next_class_name = models.CharField(max_length=60, blank=True)
    note          = models.CharField(max_length=240, blank=True)
    recorded_by   = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
                                      related_name='+')
    created_at    = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name_plural = 'class history'
        indexes = [models.Index(fields=['student', 'academic_year'])]

    def __str__(self):
        return f'{self.student.full_name} · {self.year_name} · {self.class_name} · {self.outcome}'


class DisciplineRecord(models.Model):
    """A behaviour entry: an incident (with the action taken) or a merit."""
    class Kind(models.TextChoices):
        INCIDENT = 'incident', 'Incident'
        MERIT    = 'merit',    'Merit / commendation'

    class Category(models.TextChoices):
        LATENESS   = 'lateness',   'Lateness'
        TRUANCY    = 'truancy',    'Truancy / absent without leave'
        UNIFORM    = 'uniform',    'Uniform / appearance'
        HOMEWORK   = 'homework',   'Homework not done'
        DISRESPECT = 'disrespect', 'Rudeness / disrespect'
        FIGHTING   = 'fighting',   'Fighting'
        BULLYING   = 'bullying',   'Bullying'
        CHEATING   = 'cheating',   'Exam malpractice / cheating'
        PROPERTY   = 'property',   'Damage to property'
        THEFT      = 'theft',      'Stealing'
        PHONE      = 'phone',      'Phone / device misuse'
        CONDUCT    = 'conduct',    'Good conduct'
        ACADEMIC   = 'academic',   'Academic effort'
        LEADERSHIP = 'leadership', 'Leadership'
        SERVICE    = 'service',    'Service / helpfulness'
        SPORTS     = 'sports',     'Sports / culture'
        OTHER      = 'other',      'Other'

    class Action(models.TextChoices):
        NONE        = 'none',        'No action'
        WARNING     = 'warning',     'Verbal warning'
        WRITTEN     = 'written',     'Written warning'
        DETENTION   = 'detention',   'Detention'
        DUTY        = 'duty',        'Extra duty / manual work'
        PARENT      = 'parent',      'Parent called in'
        COUNSELLING = 'counselling', 'Referred to counsellor'
        SUSPENSION  = 'suspension',  'Suspension'
        PRAISE      = 'praise',      'Praised / certificate'
        OTHER       = 'other',       'Other'

    class Severity(models.TextChoices):
        MINOR    = 'minor',    'Minor'
        MODERATE = 'moderate', 'Moderate'
        SERIOUS  = 'serious',  'Serious'

    student     = models.ForeignKey(Student, on_delete=models.CASCADE, related_name='discipline')
    date        = models.DateField(default=timezone.localdate)
    kind        = models.CharField(max_length=10, choices=Kind.choices, default=Kind.INCIDENT)
    category    = models.CharField(max_length=12, choices=Category.choices, default=Category.OTHER)
    severity    = models.CharField(max_length=10, choices=Severity.choices, default=Severity.MINOR)
    description = models.TextField()
    action      = models.CharField(max_length=12, choices=Action.choices, default=Action.NONE)
    action_note = models.CharField(max_length=240, blank=True)
    points      = models.SmallIntegerField(default=0,
                                           help_text='Merits are positive, incidents negative.')
    parent_informed = models.BooleanField(default=False)
    resolved    = models.BooleanField(default=False)
    recorded_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name='discipline_records')
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', '-created_at']
        indexes = [models.Index(fields=['student', 'date'])]

    def __str__(self):
        return f'{self.get_kind_display()} · {self.student.full_name} · {self.date}'

    def save(self, *args, **kwargs):
        # Keep the sign consistent with the kind, so totals add up.
        if self.points:
            self.points = abs(self.points) if self.kind == self.Kind.MERIT else -abs(self.points)
        super().save(*args, **kwargs)
