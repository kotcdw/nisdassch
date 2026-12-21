from django.contrib import admin

from .models import IncomeType, ExpenseType, Income, Expense, CanteenCollection, FinanceAccount, Supplier, Transfer, Reconciliation, Budget, FinanceSettings

admin.site.register([IncomeType, ExpenseType, Income, Expense, CanteenCollection, FinanceAccount, Supplier,
                     Transfer, Reconciliation, Budget, FinanceSettings])

from .models import AssetCategory, Depreciation, DepreciationRun, FixedAsset, GLAccount, JournalEntry, JournalLine  # noqa: E402


class JournalLineInline(admin.TabularInline):
    model = JournalLine
    extra = 0


@admin.register(JournalEntry)
class JournalEntryAdmin(admin.ModelAdmin):
    list_display = ('number', 'date', 'memo', 'source', 'kind')
    list_filter = ('source',)
    search_fields = ('number', 'memo', 'reference')
    inlines = [JournalLineInline]


admin.site.register([GLAccount, AssetCategory, FixedAsset, DepreciationRun, Depreciation])
