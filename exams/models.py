from decimal import Decimal
from django.db import models
from django.conf import settings
from schoolsettings.models import Term, SchoolClass, GradeType
from timetable.models import Subject


STATUS_CHOICES = [
    ('planned', 'Planned'),
    ('in_progress', 'In Progress'),
    ('marking', 'Marking'),
    ('published', 'Published'),
    ('archived', 'Archived'),
]


class ExamType(models.Model):
    """Class Test, Mid-term, End-of-term, Mock, etc."""
    name = models.CharField(max_length=60, unique=True)
    short_code = models.CharField(max_length=10, blank=True)
    weight_pct = models.PositiveSmallIntegerField(
        default=100, help_text='Percent weight toward term grade (0-100).')
    is_summative = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Exam(models.Model):
    """One exam instance for a class in a term."""
    name = models.CharField(max_length=120)
    exam_type = models.ForeignKey(ExamType, on_delete=models.PROTECT, related_name='exams')
    term = models.ForeignKey(Term, on_delete=models.PROTECT, related_name='exams')
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name='exams')
    start_date = models.DateField()
    end_date = models.DateField()
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='planned')
    # Results approval: a teacher submits the marks, the head approves
    # (which publishes them) or sends them back with a note.
    submitted_at = models.DateTimeField(null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                     null=True, blank=True, related_name='exams_submitted')
    approved_at = models.DateTimeField(null=True, blank=True)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                    null=True, blank=True, related_name='exams_approved')
    approval_note = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-start_date', 'name']

    @property
    def approval_state(self):
        if self.approved_at:
            return 'approved'
        if self.submitted_at:
            return 'submitted'
        if self.approval_note:
            return 'returned'
        return 'not_submitted'

    def __str__(self):
        return f'{self.name} · {self.school_class.name}'

    @property
    def status_colour(self):
        return {
            'planned': '#64748b', 'in_progress': '#f59e0b', 'marking': '#6366f1',
            'published': '#10b981', 'archived': '#94a3b8',
        }.get(self.status, '#64748b')

    @property
    def paper_count(self):
        return self.papers.count()

    @property
    def total_scores(self):
        return Score.objects.filter(paper__exam=self).count()


class ExamPaper(models.Model):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name='papers')
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='papers')
    total_marks = models.PositiveSmallIntegerField(default=100)
    pass_mark = models.PositiveSmallIntegerField(default=40)
    scheduled_date = models.DateField(null=True, blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=90)

    class Meta:
        ordering = ['scheduled_date', 'subject__name']
        constraints = [
            models.UniqueConstraint(
                fields=['exam', 'subject'], name='uniq_paper_per_exam_subject'),
        ]

    def __str__(self):
        return f'{self.exam.name} · {self.subject.name}'


class Score(models.Model):
    paper = models.ForeignKey(ExamPaper, on_delete=models.CASCADE, related_name='scores')
    student = models.ForeignKey(
        'students.Student', on_delete=models.CASCADE, related_name='scores')
    raw_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    remarks = models.CharField(max_length=120, blank=True)
    absent = models.BooleanField(default=False)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    graded_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-raw_score']
        constraints = [
            models.UniqueConstraint(
                fields=['paper', 'student'], name='uniq_score_per_paper_student'),
        ]

    def __str__(self):
        return f'{self.student} · {self.paper.subject.name}: {self.raw_score}'

    @property
    def percentage(self):
        if self.raw_score is None or not self.paper.total_marks:
            return None
        return float((Decimal(self.raw_score) / self.paper.total_marks) * 100)

    @property
    def grade(self):
        pct = self.percentage
        if pct is None:
            return None
        from schoolsettings.models import grades_for_class
        for g in grades_for_class(self.paper.exam.school_class):
            if g.min_score <= int(pct) <= g.max_score:
                return g
        return None

    @property
    def is_pass(self):
        if self.raw_score is None:
            return False
        return float(self.raw_score) >= self.paper.pass_mark
