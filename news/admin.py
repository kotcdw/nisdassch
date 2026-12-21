from django.contrib import admin
from .models import Announcement


@admin.register(Announcement)
class AnnouncementAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'visibility', 'status', 'is_pinned', 'published_at', 'author')
    list_filter = ('status', 'category', 'visibility', 'is_pinned')
    search_fields = ('title', 'body')
    date_hierarchy = 'published_at'
    filter_horizontal = ('target_classes',)


from news.alert_subscribers import AlertSubscriber


@admin.register(AlertSubscriber)
class AlertSubscriberAdmin(admin.ModelAdmin):
    list_display  = ('phone', 'label', 'is_verified', 'is_active', 'subscribed_at', 'last_sent_at')
    list_filter   = ('is_verified', 'is_active')
    search_fields = ('phone', 'label')
    readonly_fields = ('subscribed_at', 'verified_at', 'unsubscribed_at', 'last_sent_at', 'source_ip', 'opt_out_token')
    actions = ['reactivate_selected', 'deactivate_selected']

    def reactivate_selected(self, request, queryset):
        from django.utils import timezone
        queryset.update(is_active=True, unsubscribed_at=None)
    reactivate_selected.short_description = 'Reactivate selected subscribers'

    def deactivate_selected(self, request, queryset):
        from django.utils import timezone
        queryset.update(is_active=False, unsubscribed_at=timezone.now())
    deactivate_selected.short_description = 'Unsubscribe selected'
