from rest_framework import serializers

from finance.models import (
    IncomeType, ExpenseType, Income, Expense, CanteenCollection, FinanceAccount, Supplier, Transfer,
    Reconciliation, Budget, FinanceSettings,
)


class IncomeTypeSerializer(serializers.ModelSerializer):
    entries = serializers.IntegerField(source='entries.count', read_only=True)

    class Meta:
        model = IncomeType
        fields = ('id', 'name', 'description', 'is_active', 'gl_account', 'entries', 'created_at')


class ExpenseTypeSerializer(serializers.ModelSerializer):
    entries = serializers.IntegerField(source='entries.count', read_only=True)

    class Meta:
        model = ExpenseType
        fields = ('id', 'name', 'description', 'is_active', 'gl_account', 'entries', 'created_at')


class IncomeSerializer(serializers.ModelSerializer):
    type_name = serializers.CharField(source='income_type.name', read_only=True)
    account_name = serializers.CharField(source='account.name', read_only=True, default='')
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')

    class Meta:
        model = Income
        fields = ('id', 'income_type', 'type_name', 'amount', 'date', 'received_from', 'method',
                  'method_display', 'reference', 'description', 'term', 'account', 'account_name', 'recorded_by',
                  'recorded_by_name', 'created_at')
        read_only_fields = ('recorded_by', 'created_at')

    def validate_amount(self, v):
        if v <= 0:
            raise serializers.ValidationError('Amount must be more than zero.')
        return v


class ExpenseSerializer(serializers.ModelSerializer):
    type_name = serializers.CharField(source='expense_type.name', read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')
    supplier_name = serializers.CharField(source='supplier.name', read_only=True, default='')
    account_name = serializers.CharField(source='account.name', read_only=True, default='')
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    approved_by_name = serializers.CharField(source='approved_by.full_name', read_only=True, default='')
    has_receipt = serializers.SerializerMethodField()

    class Meta:
        model = Expense
        fields = ('id', 'expense_type', 'type_name', 'amount', 'date', 'paid_to', 'supplier', 'supplier_name',
                  'method', 'method_display', 'reference', 'description', 'term', 'account', 'account_name',
                  'status', 'status_display', 'approved_by', 'approved_by_name', 'approved_at', 'decision_note',
                  'has_receipt', 'recorded_by', 'recorded_by_name', 'created_at')
        read_only_fields = ('recorded_by', 'created_at', 'status', 'approved_by', 'approved_at', 'decision_note')

    def get_has_receipt(self, obj):
        return bool(obj.receipt)

    def validate(self, attrs):
        sup = attrs.get('supplier')
        if sup and not attrs.get('paid_to') and not (self.instance and self.instance.paid_to):
            attrs['paid_to'] = sup.name
        return attrs

    def validate_amount(self, v):
        if v <= 0:
            raise serializers.ValidationError('Amount must be more than zero.')
        return v


class CanteenCollectionSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source='school_class.name', read_only=True, default='')
    student_name = serializers.CharField(source='student.full_name', read_only=True, default='')
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')

    class Meta:
        model = CanteenCollection
        fields = ('id', 'date', 'school_class', 'class_name', 'student', 'student_name', 'pupils',
                  'amount', 'method', 'notes', 'term', 'account', 'recorded_by', 'recorded_by_name', 'created_at')
        read_only_fields = ('recorded_by', 'created_at')

    def validate_amount(self, v):
        if v <= 0:
            raise serializers.ValidationError('Amount must be more than zero.')
        return v


class FinanceAccountSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    balance = serializers.SerializerMethodField()

    class Meta:
        model = FinanceAccount
        fields = ('id', 'name', 'kind', 'kind_display', 'bank_name', 'account_number', 'opening_balance',
                  'opening_date', 'methods', 'is_active', 'balance', 'created_at')

    def get_balance(self, obj):
        bal = self.context.get('balances')
        return bal.get(obj.id, obj.opening_balance) if bal is not None else None

    def validate_methods(self, v):
        allowed = {'cash', 'momo', 'bank', 'cheque', 'card'}
        parts = [m.strip().lower() for m in (v or '').split(',') if m.strip()]
        bad = [m for m in parts if m not in allowed]
        if bad:
            raise serializers.ValidationError(f'Unknown method(s): {", ".join(bad)}.')
        return ','.join(dict.fromkeys(parts))


class SupplierSerializer(serializers.ModelSerializer):
    total_paid = serializers.SerializerMethodField()

    class Meta:
        model = Supplier
        fields = ('id', 'name', 'contact_person', 'phone', 'email', 'address', 'tin', 'notes', 'is_active',
                  'total_paid', 'created_at')

    def get_total_paid(self, obj):
        from django.db.models import Sum
        return Expense.objects.filter(supplier=obj).aggregate(s=Sum('amount'))['s'] or 0


class TransferSerializer(serializers.ModelSerializer):
    from_name = serializers.CharField(source='from_account.name', read_only=True)
    to_name = serializers.CharField(source='to_account.name', read_only=True)
    recorded_by_name = serializers.CharField(source='recorded_by.full_name', read_only=True, default='')

    class Meta:
        model = Transfer
        fields = ('id', 'from_account', 'from_name', 'to_account', 'to_name', 'amount', 'date', 'reference',
                  'note', 'recorded_by', 'recorded_by_name', 'created_at')
        read_only_fields = ('recorded_by', 'created_at')

    def validate(self, attrs):
        a = attrs.get('from_account', getattr(self.instance, 'from_account', None))
        b = attrs.get('to_account', getattr(self.instance, 'to_account', None))
        if a and b and a == b:
            raise serializers.ValidationError('Pick two different accounts.')
        if attrs.get('amount') is not None and attrs['amount'] <= 0:
            raise serializers.ValidationError({'amount': 'Amount must be more than zero.'})
        return attrs


class ReconciliationSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source='account.name', read_only=True)
    difference = serializers.DecimalField(max_digits=14, decimal_places=2, read_only=True)
    done_by_name = serializers.CharField(source='done_by.full_name', read_only=True, default='')

    class Meta:
        model = Reconciliation
        fields = ('id', 'account', 'account_name', 'statement_date', 'statement_balance', 'book_balance',
                  'difference', 'notes', 'done_by', 'done_by_name', 'created_at')
        read_only_fields = ('book_balance', 'done_by', 'created_at')


class BudgetSerializer(serializers.ModelSerializer):
    type_name = serializers.CharField(source='expense_type.name', read_only=True)
    term_name = serializers.SerializerMethodField()
    year_name = serializers.CharField(source='academic_year.name', read_only=True, default='')

    class Meta:
        model = Budget
        fields = ('id', 'expense_type', 'type_name', 'term', 'term_name', 'academic_year', 'year_name',
                  'amount', 'notes', 'created_at')

    def get_term_name(self, obj):
        return str(obj.term) if obj.term_id else ''

    def validate(self, attrs):
        term = attrs.get('term', getattr(self.instance, 'term', None))
        year = attrs.get('academic_year', getattr(self.instance, 'academic_year', None))
        if bool(term) == bool(year):
            raise serializers.ValidationError('Set the budget for a term or for a whole year (one of them).')
        if attrs.get('amount') is not None and attrs['amount'] < 0:
            raise serializers.ValidationError({'amount': 'Amount cannot be negative.'})
        qs = Budget.objects.filter(expense_type=attrs.get('expense_type', getattr(self.instance, 'expense_type', None)),
                                   term=term, academic_year=year)
        if self.instance:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise serializers.ValidationError('There is already a budget for this type and period. Edit that one.')
        return attrs


class FinanceSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = FinanceSettings
        fields = ('lock_date', 'approval_threshold', 'sibling_order', 'sibling_stacks', 'gl_built_at', 'updated_at')
        read_only_fields = ('gl_built_at',)
