from django.contrib import admin
from .models import Department, StaffProfile, LeaveRequest, PayrollRun

@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ('name','head')

@admin.register(StaffProfile)
class StaffProfileAdmin(admin.ModelAdmin):
    list_display = ('staff_no','user','job_title','department','status','monthly_salary')
    list_filter = ('status','department')
    search_fields = ('user__full_name','staff_no','job_title')

@admin.register(LeaveRequest)
class LeaveRequestAdmin(admin.ModelAdmin):
    list_display = ('staff','leave_type','start_date','end_date','status','created_at')
    list_filter = ('status','leave_type')

@admin.register(PayrollRun)
class PayrollRunAdmin(admin.ModelAdmin):
    list_display = ('year','month','total_gross','processed_at','processed_by')
