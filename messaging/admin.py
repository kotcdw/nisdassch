from django.contrib import admin
from .models import SmsTemplate, SmsCampaign, SmsMessage

@admin.register(SmsTemplate)
class SmsTemplateAdmin(admin.ModelAdmin):
    list_display = ('name','is_active','created_at')

@admin.register(SmsCampaign)
class SmsCampaignAdmin(admin.ModelAdmin):
    list_display = ('name','status','scope','recipient_count','sent_count','failed_count','created_at')
    list_filter = ('status','scope')

@admin.register(SmsMessage)
class SmsMessageAdmin(admin.ModelAdmin):
    list_display = ('phone','recipient_name','status','created_at','campaign')
    list_filter = ('status',)
    search_fields = ('phone','recipient_name')
