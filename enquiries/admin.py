from django.contrib import admin
from .models import Enquiry, VisitorLog
from .services import enroll_enquiry


@admin.register(Enquiry)
class EnquiryAdmin(admin.ModelAdmin):
    list_display = ('student_name','parent_name','phone','desired_class','status','created_at')
    list_filter = ('status','source')
    search_fields = ('student_name','parent_name','phone','email')
    readonly_fields = ('student',)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if obj.status == 'enrolled':
            enroll_enquiry(obj)

@admin.register(VisitorLog)
class VisitorLogAdmin(admin.ModelAdmin):
    list_display = ('name','purpose','host_name','arrived_at','departed_at')
    list_filter = ('purpose',)
