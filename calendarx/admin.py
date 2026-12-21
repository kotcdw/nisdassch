from django.contrib import admin
from .models import Event

@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'event_type', 'start_date', 'end_date', 'all_day', 'is_published')
    list_filter = ('event_type', 'is_published', 'all_day')
    date_hierarchy = 'start_date'
    filter_horizontal = ('target_classes',)
    search_fields = ('title', 'location', 'description')
