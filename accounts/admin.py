from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserCreationForm as BaseCreateForm
from django import forms
from .models import User


class UserCreationForm(BaseCreateForm):
    class Meta:
        model = User
        fields = ('email', 'full_name', 'role')


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    add_form = UserCreationForm
    model = User
    list_display  = ('email', 'full_name', 'role', 'is_active', 'date_joined')
    list_filter   = ('role', 'is_active', 'is_staff')
    search_fields = ('email', 'full_name', 'phone')
    ordering = ('full_name',)
    readonly_fields = ('last_login', 'date_joined', 'last_login_ip')
    fieldsets = (
        ('Login',   {'fields': ('email', 'password')}),
        ('Profile', {'fields': ('full_name', 'role', 'phone', 'avatar')}),
        ('Status',  {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('Audit',   {'fields': ('date_joined', 'last_login', 'last_login_ip')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'full_name', 'role', 'password1', 'password2'),
        }),
    )


# ─────────────────────────────────────────────────────────────────
# Data-subject requests (Act 843 §33–39) — surfaced to the DPO
# ─────────────────────────────────────────────────────────────────
from accounts.data_request_model import DataSubjectRequest


@admin.register(DataSubjectRequest)
class DataSubjectRequestAdmin(admin.ModelAdmin):
    list_display  = ('received_at', 'kind', 'full_name', 'contact', 'status', 'due_date')
    list_filter   = ('status', 'kind')
    search_fields = ('full_name', 'email', 'phone', 'detail')
    readonly_fields = ('received_at', 'source_ip', 'due_date')
    date_hierarchy = 'received_at'

    def contact(self, obj):
        return obj.email or obj.phone or '—'
    contact.short_description = 'Reach via'
