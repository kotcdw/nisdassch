"""Core school configuration: the profile of the school itself,
academic calendar (years + terms), programs + classes, and the
grading scale that every mark will be measured against.

Every model here is read by the rest of the system — the Students
module slots a child into a Program+Class; Billing dates line up
with Terms; report cards translate marks into GradeTypes. Setting
these up correctly is why Sprint 1 ships before anything else.
"""
from django.conf import settings as djsettings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone


# ================================================================
# 1. School profile — a single row, edited in place.
# ================================================================
class SchoolProfile(models.Model):
    name            = models.CharField(max_length=160, default='Naylor International S.D.A School')
    short_name      = models.CharField(max_length=24,  default='NISDAS',
                                       help_text='Used on report cards and SMS sender ID.')
    motto           = models.CharField(max_length=160, blank=True,
                                       default='Knowledge, Character, Service')
    logo            = models.ImageField(upload_to='school/', blank=True, null=True)

    address         = models.CharField(max_length=240, blank=True)
    phone           = models.CharField(max_length=40,  blank=True)
    email           = models.EmailField(blank=True)
    website         = models.URLField(blank=True)

    headmaster_name = models.CharField(max_length=120, blank=True)
    established     = models.PositiveSmallIntegerField(blank=True, null=True,
                                                      help_text='Year the school was founded.')

    country         = models.CharField(max_length=60, default='Ghana')
    currency        = models.CharField(max_length=6,  default='GHS',
                                       help_text='3-letter currency code (e.g. GHS, NGN, USD).')
    currency_symbol = models.CharField(max_length=4,  default='₵')
    timezone_name   = models.CharField(max_length=60, default='Africa/Accra')

    # SMS gateway — populated later; kept here so a Head can edit it in one place.
    # ── Assessment / report cards ──
    ASSESSMENT_METHODS = [
        ('weighted', 'Weighted exam types (each exam counts by its own weight)'),
        ('ca_exam',  'Class score + exam (e.g. 30% / 70%)'),
    ]
    assessment_method = models.CharField(
        max_length=12, choices=ASSESSMENT_METHODS, default='ca_exam',
        help_text='How subject marks are combined on terminal report cards.')
    ca_weight = models.PositiveSmallIntegerField(
        default=30, help_text='Class score percentage when using "Class score + exam". The exam takes the rest.')

    sms_sender_id   = models.CharField(max_length=11, blank=True,
                                       help_text='Short name that appears on outgoing SMS. Max 11 chars.')
    sms_provider    = models.CharField(max_length=40, blank=True, default='Hubtel')

    updated_at      = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name  = 'school profile'
        verbose_name_plural = 'school profile'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # Enforce single-row: always id=1.
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class Campus(models.Model):
    """Optional multi-campus support — a school with more than one site."""
    name = models.CharField(max_length=120, unique=True)
    code = models.CharField(max_length=12, unique=True)
    address = models.CharField(max_length=240, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    head_name = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


# ================================================================
# 2. Academic calendar — years, then terms inside each year.
# ================================================================
class AcademicYear(models.Model):
    name        = models.CharField(max_length=24, unique=True,
                                   help_text='e.g. 2026/2027')
    start_date  = models.DateField()
    end_date    = models.DateField()
    is_current  = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-start_date']

    def __str__(self):
        return self.name

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({'end_date': 'End date must be after the start date.'})

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_current:
                AcademicYear.objects.exclude(pk=self.pk).update(is_current=False)
            super().save(*args, **kwargs)

    @property
    def term_count(self):
        return self.terms.count()

    @property
    def is_active_now(self):
        today = timezone.now().date()
        return self.start_date <= today <= self.end_date


class Term(models.Model):
    class Name(models.TextChoices):
        FIRST  = 'first',  'First Term'
        SECOND = 'second', 'Second Term'
        THIRD  = 'third',  'Third Term'

    academic_year = models.ForeignKey(AcademicYear, on_delete=models.CASCADE, related_name='terms')
    name          = models.CharField(max_length=10, choices=Name.choices)
    start_date    = models.DateField()
    end_date      = models.DateField()
    vacation_date = models.DateField(blank=True, null=True,
                                     help_text='Date school breaks for the term. Appears on report cards.')
    reopening_date= models.DateField(blank=True, null=True,
                                     help_text='Date school resumes for the next term.')
    is_current    = models.BooleanField(default=False)

    class Meta:
        ordering = ['academic_year', 'name']
        constraints = [
            models.UniqueConstraint(fields=['academic_year', 'name'], name='uniq_term_per_year'),
        ]

    def __str__(self):
        return f'{self.get_name_display()} · {self.academic_year.name}'

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({'end_date': 'End date must be after the start date.'})

    def save(self, *args, **kwargs):
        with transaction.atomic():
            if self.is_current:
                Term.objects.exclude(pk=self.pk).update(is_current=False)
            super().save(*args, **kwargs)


# ================================================================
# 3. Programs and classes — the academic structure.
# ================================================================
class Program(models.Model):
    """A programme offered by the school — Creche, KG, Primary, JHS, SHS."""
    name        = models.CharField(max_length=60, unique=True)
    code        = models.CharField(max_length=6, unique=True,
                                   help_text='Short code used on IDs. e.g. JHS')
    level       = models.PositiveSmallIntegerField(default=0,
                                                   help_text='Sort order (lower first).')
    description = models.CharField(max_length=240, blank=True)
    is_active   = models.BooleanField(default=True)

    class Meta:
        ordering = ['level', 'name']

    def __str__(self):
        return self.name

    @property
    def class_count(self):
        return self.classes.count()


class SchoolClass(models.Model):
    """A single class — e.g. JHS 1A, Primary 4B."""
    program       = models.ForeignKey(Program, on_delete=models.CASCADE, related_name='classes')
    campus        = models.ForeignKey('schoolsettings.Campus', on_delete=models.SET_NULL, null=True, blank=True, related_name='classes')
    name          = models.CharField(max_length=40,
                                     help_text='e.g. JHS 1A, Basic 4B.')
    capacity      = models.PositiveSmallIntegerField(default=40)
    order         = models.PositiveSmallIntegerField(default=0)
    grade_scale   = models.ForeignKey('schoolsettings.GradeScale', on_delete=models.SET_NULL,
                                      null=True, blank=True, related_name='classes',
                                      help_text='Grading scale for this class. Empty = the school\'s default scale.')
    class_teacher = models.ForeignKey(djsettings.AUTH_USER_MODEL,
                                      on_delete=models.SET_NULL, blank=True, null=True,
                                      related_name='classes_as_teacher',
                                      limit_choices_to={'role': 'teacher'})
    is_active     = models.BooleanField(default=True)

    class Meta:
        ordering = ['program__level', 'order', 'name']
        constraints = [
            models.UniqueConstraint(fields=['program', 'name'], name='uniq_class_per_program'),
        ]

    def __str__(self):
        return self.name


# ================================================================
# 4. Grading scale — translates marks into letter grades + remarks.
# ================================================================
class GradeScale(models.Model):
    """A named set of grade types, e.g. "BECE 1–9" for JHS or "KG descriptors".

    Classes are assigned to a scale. Grade types with no scale form the
    school's default scale, used by every class without one.
    """
    name        = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=240, blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class GradeType(models.Model):
    scale      = models.ForeignKey(GradeScale, on_delete=models.CASCADE, null=True, blank=True,
                                   related_name='grades',
                                   help_text='Empty = part of the school\'s default scale.')
    name       = models.CharField(max_length=4,
                                  help_text='Grade label — e.g. A+, B, F.')
    min_score  = models.PositiveSmallIntegerField(help_text='Lowest mark (inclusive) for this grade.')
    max_score  = models.PositiveSmallIntegerField(help_text='Highest mark (inclusive) for this grade.')
    remark     = models.CharField(max_length=40, help_text='e.g. Excellent, Very Good, Fail.')
    gpa        = models.DecimalField(max_digits=3, decimal_places=2, default=0,
                                     help_text='Grade point (0.00–4.00).')
    is_pass    = models.BooleanField(default=True)

    class Meta:
        ordering = ['-min_score']
        constraints = [
            models.UniqueConstraint(fields=['scale', 'name'], name='uniq_grade_name_per_scale'),
        ]

    def __str__(self):
        return f'{self.name} ({self.min_score}-{self.max_score})'

    def clean(self):
        if self.min_score > self.max_score:
            raise ValidationError({'max_score': 'Max score must be ≥ min score.'})
        if self.max_score > 100:
            raise ValidationError({'max_score': 'Score cannot exceed 100.'})

    @staticmethod
    def default_scale():
        """Standard West African / WASSCE-style grading scale."""
        return [
            dict(name='A+', min_score=90, max_score=100, remark='Excellent',       gpa=4.00, is_pass=True),
            dict(name='A',  min_score=80, max_score=89,  remark='Very Good',       gpa=3.75, is_pass=True),
            dict(name='B+', min_score=75, max_score=79,  remark='Good',            gpa=3.50, is_pass=True),
            dict(name='B',  min_score=70, max_score=74,  remark='Above Average',   gpa=3.00, is_pass=True),
            dict(name='C+', min_score=65, max_score=69,  remark='Average',         gpa=2.50, is_pass=True),
            dict(name='C',  min_score=60, max_score=64,  remark='Credit',          gpa=2.00, is_pass=True),
            dict(name='D+', min_score=55, max_score=59,  remark='Pass',            gpa=1.50, is_pass=True),
            dict(name='D',  min_score=50, max_score=54,  remark='Weak Pass',       gpa=1.00, is_pass=True),
            dict(name='E',  min_score=40, max_score=49,  remark='Weak',            gpa=0.50, is_pass=False),
            dict(name='F',  min_score=0,  max_score=39,  remark='Fail',            gpa=0.00, is_pass=False),
        ]


def grades_for_class(school_class):
    """The grade types that apply to a class, highest first.

    A class with its own scale uses that scale (when it has any grades);
    every other class uses the school's default scale.
    """
    scale_id = getattr(school_class, 'grade_scale_id', None) if school_class is not None else None
    if scale_id:
        own = list(GradeType.objects.filter(scale_id=scale_id).order_by('-min_score'))
        if own:
            return own
    return list(GradeType.objects.filter(scale__isnull=True).order_by('-min_score'))
