from django.contrib import admin
from .models import Period, Subject, Lesson, SubjectLoad, Substitution


@admin.register(Period)
class PeriodAdmin(admin.ModelAdmin):
    list_display = ('name', 'start_time', 'end_time', 'position', 'is_break')
    list_editable = ('position', 'is_break')
    ordering = ('position', 'start_time')


@admin.register(Subject)
class SubjectAdmin(admin.ModelAdmin):
    list_display = ('name', 'code', 'color')
    search_fields = ('name', 'code')


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ('school_class', 'day', 'period', 'subject', 'teacher', 'room')
    list_filter = ('school_class', 'day', 'subject', 'teacher')
    autocomplete_fields = ('subject',)


@admin.register(SubjectLoad)
class SubjectLoadAdmin(admin.ModelAdmin):
    list_display = ('school_class', 'subject', 'teacher', 'periods_per_week', 'max_per_day', 'room')
    list_filter = ('school_class', 'subject', 'teacher')


@admin.register(Substitution)
class SubstitutionAdmin(admin.ModelAdmin):
    list_display = ('date', 'lesson', 'substitute', 'reason')
    list_filter = ('date', 'substitute')
    date_hierarchy = 'date'
