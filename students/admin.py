from django.contrib import admin
from .models import Student, Guardian


class GuardianInline(admin.TabularInline):
    model = Guardian
    extra = 0


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display  = ('admission_no', 'full_name', 'school_class', 'stage', 'is_active')
    list_filter   = ('stage', 'is_active', 'school_class__program', 'gender')
    search_fields = ('admission_no', 'full_name')
    inlines       = [GuardianInline]
    autocomplete_fields = ['school_class']


from .models import ClassHistory, DisciplineRecord  # noqa: E402


@admin.register(ClassHistory)
class ClassHistoryAdmin(admin.ModelAdmin):
    list_display = ('student', 'year_name', 'class_name', 'outcome', 'next_class_name', 'created_at')
    list_filter = ('outcome', 'academic_year')
    search_fields = ('student__full_name', 'student__admission_no')


@admin.register(DisciplineRecord)
class DisciplineRecordAdmin(admin.ModelAdmin):
    list_display = ('student', 'date', 'kind', 'category', 'action', 'points', 'parent_informed')
    list_filter = ('kind', 'category', 'action')
    search_fields = ('student__full_name', 'student__admission_no', 'description')
