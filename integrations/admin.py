from django.contrib import admin

from .models import BankStatementImport, BankStatementLine, Integration, IntegrationSubmission


@admin.register(Integration)
class IntegrationAdmin(admin.ModelAdmin):
    list_display = ('name', 'key', 'mode', 'enabled', 'last_test_ok', 'updated_at')
    list_filter = ('mode', 'enabled')
    search_fields = ('name', 'key', 'base_url')


@admin.register(IntegrationSubmission)
class IntegrationSubmissionAdmin(admin.ModelAdmin):
    list_display = ('reference', 'integration', 'status', 'attempts', 'created_at')
    list_filter = ('integration', 'status')


@admin.register(BankStatementImport)
class BankStatementImportAdmin(admin.ModelAdmin):
    list_display = ('bank_name', 'filename', 'rows_total', 'rows_matched', 'status', 'created_at')
    list_filter = ('status',)


@admin.register(BankStatementLine)
class BankStatementLineAdmin(admin.ModelAdmin):
    list_display = ('statement', 'date', 'reference', 'amount', 'matched_invoice')
    list_filter = ('statement',)
