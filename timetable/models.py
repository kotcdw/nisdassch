from django.db import models
from django.conf import settings
from schoolsettings.models import SchoolClass


DAY_CHOICES = [
    (1, 'Monday'), (2, 'Tuesday'), (3, 'Wednesday'),
    (4, 'Thursday'), (5, 'Friday'), (6, 'Saturday'),
]


class Period(models.Model):
    name = models.CharField(max_length=40)
    start_time = models.TimeField()
    end_time = models.TimeField()
    position = models.PositiveSmallIntegerField(default=0)
    is_break = models.BooleanField(default=False)

    class Meta:
        ordering = ['position', 'start_time']

    def __str__(self):
        return f'{self.name} · {self.start_time:%H:%M}–{self.end_time:%H:%M}'

    @property
    def span(self):
        return f'{self.start_time:%H:%M}–{self.end_time:%H:%M}'


class Subject(models.Model):
    name = models.CharField(max_length=60, unique=True)
    code = models.CharField(max_length=10, blank=True)
    # palette hint (hue for the chip background)
    color = models.CharField(max_length=10, default='#6366f1')

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Lesson(models.Model):
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, related_name='lessons')
    day = models.PositiveSmallIntegerField(choices=DAY_CHOICES)
    period = models.ForeignKey(Period, on_delete=models.CASCADE, related_name='lessons')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='lessons')
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='lessons',
        limit_choices_to={'role': 'teacher'})
    room = models.CharField(max_length=40, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['day', 'period__position']
        constraints = [
            models.UniqueConstraint(
                fields=['school_class', 'day', 'period'],
                name='uniq_lesson_per_class_slot'),
        ]
        indexes = [
            models.Index(fields=['school_class', 'day']),
            models.Index(fields=['teacher', 'day']),
        ]

    def __str__(self):
        return f'{self.school_class} · {self.get_day_display()} · {self.period.name}'


class SubjectLoad(models.Model):
    """How many periods a week a class has of a subject, and who teaches it.

    The timetable generator reads these rows and places that many lessons
    for each class, avoiding teacher, class and room clashes.
    """
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, related_name='subject_loads')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name='loads')
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='subject_loads')
    periods_per_week = models.PositiveSmallIntegerField(default=4)
    max_per_day = models.PositiveSmallIntegerField(
        default=2, help_text='Most periods of this subject the class may have on one day.')
    room = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ['school_class__name', 'subject__name']
        constraints = [
            models.UniqueConstraint(fields=['school_class', 'subject'], name='uniq_load_per_class_subject'),
        ]

    def __str__(self):
        return f'{self.school_class} · {self.subject} × {self.periods_per_week}'


class Substitution(models.Model):
    """Cover for one lesson on one date, when its teacher is away."""
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name='substitutions')
    date = models.DateField()
    substitute = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='substitutions')
    reason = models.CharField(max_length=120, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
        null=True, blank=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-date', 'lesson__period__position']
        constraints = [
            models.UniqueConstraint(fields=['lesson', 'date'], name='uniq_substitution_per_lesson_date'),
        ]

    def __str__(self):
        return f'{self.lesson} on {self.date} → {self.substitute or "unassigned"}'
