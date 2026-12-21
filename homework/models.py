from django.db import models
from django.conf import settings
from django.utils import timezone
from schoolsettings.models import SchoolClass
from timetable.models import Subject


STATUS_CHOICES = [
    ('draft', 'Draft'),
    ('published', 'Published'),
    ('closed', 'Closed'),
]


class Assignment(models.Model):
    title = models.CharField(max_length=160)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='homework_assignments')
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name='homework_assignments')
    teacher = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='homework_given', limit_choices_to={'role': 'teacher'})
    instructions = models.TextField(blank=True,
        help_text='What students need to do — markdown-ish plain text.')
    assigned_date = models.DateField(default=timezone.localdate)
    due_date = models.DateField()
    total_marks = models.PositiveSmallIntegerField(default=10)
    attachment = models.FileField(upload_to='homework/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-due_date', 'title']
        indexes = [
            models.Index(fields=['school_class', 'status']),
            models.Index(fields=['due_date']),
        ]

    def __str__(self):
        return f'{self.title} · {self.subject.name}'

    @property
    def status_colour(self):
        return {'draft': '#64748b', 'published': '#10b981', 'closed': '#f97316'}.get(self.status, '#64748b')

    @property
    def is_overdue(self):
        return self.status == 'published' and self.due_date < timezone.localdate()

    @property
    def days_remaining(self):
        return (self.due_date - timezone.localdate()).days

    @property
    def submission_count(self):
        return self.submissions.count()

    @property
    def submitted_count(self):
        return self.submissions.filter(status='submitted').count()

    @property
    def graded_count(self):
        return self.submissions.filter(status='graded').count()


SUB_STATUS_CHOICES = [
    ('pending', 'Pending'),
    ('submitted', 'Submitted'),
    ('late', 'Late'),
    ('graded', 'Graded'),
    ('missing', 'Missing'),
]


class Submission(models.Model):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name='submissions')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='homework_submissions')
    submission_text = models.TextField(blank=True)
    attachment = models.FileField(upload_to='homework/submissions/', blank=True, null=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=SUB_STATUS_CHOICES, default='pending')
    marks_awarded = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    teacher_feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['student__full_name']
        constraints = [
            models.UniqueConstraint(fields=['assignment', 'student'], name='uniq_submission_per_assignment'),
        ]

    def __str__(self):
        return f'{self.student} · {self.assignment.title}'

    @property
    def status_colour(self):
        return {
            'pending': '#64748b', 'submitted': '#6366f1', 'late': '#f59e0b',
            'graded': '#10b981', 'missing': '#ef4444',
        }.get(self.status, '#64748b')

    @property
    def percentage(self):
        if self.marks_awarded is None or not self.assignment.total_marks:
            return None
        return round(float(self.marks_awarded) / self.assignment.total_marks * 100, 1)


class Quiz(models.Model):
    """A simple online quiz / CBT. Questions are stored as JSON:
    [{"question": "...", "options": ["A", "B"], "answer": 0, "marks": 1}, ...]
    """
    title = models.CharField(max_length=160)
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name='quizzes')
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name='quizzes')
    instructions = models.TextField(blank=True)
    duration_minutes = models.PositiveSmallIntegerField(default=20)
    questions = models.JSONField(default=list, blank=True)
    is_published = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} · {self.subject.name}'

    @property
    def max_score(self):
        total = 0
        for q in self.questions or []:
            try:
                total += float(q.get('marks', 1) or 1)
            except Exception:
                total += 1
        return total


class QuizAttempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name='attempts')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='quiz_attempts')
    answers = models.JSONField(default=list, blank=True)
    score = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    max_score = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    submitted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-submitted_at']
        constraints = [models.UniqueConstraint(fields=['quiz', 'student'], name='uniq_quiz_attempt')]

    def __str__(self):
        return f'{self.student} · {self.quiz} · {self.score}/{self.max_score}'
