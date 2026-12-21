from django.db import models
from django.conf import settings

PROMOTION_CHOICES = [
    ('pending',  'Pending'),
    ('promoted', 'Promoted'),
    ('repeat',   'Repeat class'),
    ('withheld', 'Withheld'),
]


class ReportRemark(models.Model):
    """Teacher + head remarks and promotion decision per student per exam."""
    exam = models.ForeignKey('exams.Exam', on_delete=models.CASCADE, related_name='report_remarks')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='report_remarks')
    class_teacher_remark = models.TextField(blank=True)
    head_teacher_remark  = models.TextField(blank=True)
    conduct = models.CharField(max_length=60, blank=True, help_text='Brief conduct note')
    interest = models.CharField(max_length=60, blank=True, help_text="Pupil's interests, as shown on GES report cards")
    attitude = models.CharField(max_length=60, blank=True, help_text='Attitude to work and to others')
    attendance_summary = models.CharField(max_length=60, blank=True,
                                          help_text='Auto-populated from attendance records')
    position_in_class = models.PositiveSmallIntegerField(null=True, blank=True)
    class_size = models.PositiveSmallIntegerField(null=True, blank=True)
    promotion = models.CharField(max_length=20, choices=PROMOTION_CHOICES, default='pending')
    next_term_begins = models.DateField(null=True, blank=True)
    signed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                  null=True, blank=True, related_name='signed_remarks')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['exam', 'student'], name='uniq_remark_per_exam_student'),
        ]
        ordering = ['student__full_name']

    def __str__(self):
        return f'{self.student} · {self.exam.name}'

    @property
    def promotion_colour(self):
        return {'pending':'#64748b','promoted':'#10b981','repeat':'#ef4444','withheld':'#f59e0b'}.get(self.promotion,'#64748b')


COMMENT_CATEGORIES = [
    ('conduct', 'Conduct'),
    ('attitude', 'Attitude'),
    ('interest', 'Interest'),
    ('class_teacher', "Class teacher's remark"),
    ('head_teacher', "Headmaster's remark"),
]


class CommentTemplate(models.Model):
    """A ready-made comment teachers pick when writing report-card remarks."""
    category = models.CharField(max_length=20, choices=COMMENT_CATEGORIES)
    text = models.CharField(max_length=240)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                   null=True, blank=True, related_name='comment_templates')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['category', 'text']
        constraints = [models.UniqueConstraint(fields=['category', 'text'], name='uniq_comment_per_category')]

    def __str__(self):
        return f'{self.get_category_display()}: {self.text}'
