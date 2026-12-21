from django.contrib import admin
from .models import ReportRemark

@admin.register(ReportRemark)
class ReportRemarkAdmin(admin.ModelAdmin):
    list_display = ('student','exam','position_in_class','promotion','signed_by','updated_at')
    list_filter = ('promotion','exam')
    search_fields = ('student__full_name',)
