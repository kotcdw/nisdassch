from django.contrib import admin
from .models import SchoolProfile, AcademicYear, Term, Program, SchoolClass, GradeType


@admin.register(SchoolProfile)
class SchoolProfileAdmin(admin.ModelAdmin):
    list_display = ('name', 'short_name', 'phone', 'updated_at')

    def has_add_permission(self, request):
        return not SchoolProfile.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


class TermInline(admin.TabularInline):
    model = Term
    extra = 0


@admin.register(AcademicYear)
class AcademicYearAdmin(admin.ModelAdmin):
    list_display = ('name', 'start_date', 'end_date', 'is_current')
    list_filter  = ('is_current',)
    search_fields = ('name',)
    inlines = [TermInline]


@admin.register(Term)
class TermAdmin(admin.ModelAdmin):
    list_display  = ('__str__', 'start_date', 'end_date', 'is_current')
    list_filter   = ('academic_year', 'is_current')


class SchoolClassInline(admin.TabularInline):
    model = SchoolClass
    extra = 0
    fields = ('name', 'capacity', 'order', 'class_teacher', 'is_active')


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
    list_display  = ('name', 'code', 'level', 'is_active', 'class_count')
    list_filter   = ('is_active',)
    search_fields = ('name', 'code')
    ordering      = ('level', 'name')
    inlines       = [SchoolClassInline]


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display  = ('name', 'program', 'capacity', 'class_teacher', 'is_active')
    list_filter   = ('program', 'is_active')
    search_fields = ('name',)


@admin.register(GradeType)
class GradeTypeAdmin(admin.ModelAdmin):
    list_display  = ('name', 'min_score', 'max_score', 'remark', 'gpa', 'is_pass')
    list_filter   = ('is_pass',)
    ordering      = ('-min_score',)
