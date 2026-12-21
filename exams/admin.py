from django.contrib import admin
from .models import ExamType, Exam, ExamPaper, Score


class ExamPaperInline(admin.TabularInline):
    model = ExamPaper
    extra = 0


@admin.register(ExamType)
class ExamTypeAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_code', 'weight_pct', 'is_summative')
    list_editable = ('weight_pct', 'is_summative')


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ('name', 'exam_type', 'school_class', 'term', 'start_date', 'status')
    list_filter = ('status', 'exam_type', 'term', 'school_class')
    date_hierarchy = 'start_date'
    inlines = [ExamPaperInline]


@admin.register(ExamPaper)
class ExamPaperAdmin(admin.ModelAdmin):
    list_display = ('exam', 'subject', 'total_marks', 'pass_mark', 'scheduled_date')
    list_filter = ('exam', 'subject')


@admin.register(Score)
class ScoreAdmin(admin.ModelAdmin):
    list_display = ('student', 'paper', 'raw_score', 'absent', 'graded_at')
    list_filter = ('paper__exam', 'absent')
    search_fields = ('student__first_name', 'student__last_name', 'student__admission_number')
