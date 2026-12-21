from django.contrib import admin
from .models import Assignment, Submission


class SubmissionInline(admin.TabularInline):
    model = Submission
    extra = 0
    readonly_fields = ('submitted_at', 'graded_at')


@admin.register(Assignment)
class AssignmentAdmin(admin.ModelAdmin):
    list_display = ('title', 'subject', 'school_class', 'teacher', 'due_date', 'status')
    list_filter = ('status', 'subject', 'school_class')
    date_hierarchy = 'due_date'
    inlines = [SubmissionInline]


@admin.register(Submission)
class SubmissionAdmin(admin.ModelAdmin):
    list_display = ('student', 'assignment', 'status', 'marks_awarded', 'submitted_at')
    list_filter = ('status', 'assignment__subject')
    search_fields = ('student__full_name', 'student__admission_number')
