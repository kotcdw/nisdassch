from django.contrib import admin
from .models import Session, Record


class RecordInline(admin.TabularInline):
    model = Record
    extra = 0


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display  = ('date', 'school_class', 'taken_by', 'present_pct')
    list_filter   = ('school_class__program', 'school_class', 'date')
    date_hierarchy = 'date'
    autocomplete_fields = ['school_class']
    inlines = [RecordInline]


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    list_display  = ('student', 'session', 'status', 'marked_at')
    list_filter   = ('status', 'session__school_class', 'session__date')
    search_fields = ('student__full_name', 'student__admission_no')
