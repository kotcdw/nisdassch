from django.contrib import admin
from .models import FeeItem, Invoice, InvoiceLine, Payment, MomoTransaction


class InvoiceLineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0


@admin.register(FeeItem)
class FeeItemAdmin(admin.ModelAdmin):
    list_display = ('name','category','amount','school_class','is_recurring_per_term','is_active')
    list_filter = ('category','is_active','school_class')
    list_editable = ('amount','is_active')


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('number','student','term','total_amount','amount_paid','status','issue_date','due_date')
    list_filter = ('status','term')
    search_fields = ('number','student__full_name')
    inlines = [InvoiceLineInline, PaymentInline]
    readonly_fields = ('total_amount','amount_paid')


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('invoice','method','amount','status','paid_at','received_by')
    list_filter = ('method','status')


@admin.register(MomoTransaction)
class MomoTransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_id','invoice','provider','phone','amount','status','created_at')
    list_filter = ('provider','status')
    readonly_fields = ('raw_response',)
