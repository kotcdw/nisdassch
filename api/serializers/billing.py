from rest_framework import serializers
from billing.models import (
    CreditEntry, FeeDiscount, FeeInstallment, FeeItem, Invoice, InvoiceLine, LateFeeRule, Payment, Refund,
    StudentFeeItem,
)


class FeeItemSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source='school_class.name', read_only=True)

    class Meta:
        model = FeeItem
        fields = '__all__'


class InvoiceLineSerializer(serializers.ModelSerializer):
    fee_item_name = serializers.CharField(source='fee_item.name', read_only=True)
    line_total = serializers.SerializerMethodField()

    class Meta:
        model = InvoiceLine
        fields = '__all__'

    def get_line_total(self, obj):
        return float(obj.amount) * obj.quantity


class RefundSerializer(serializers.ModelSerializer):
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    refunded_by_name = serializers.CharField(source='refunded_by.full_name', read_only=True, default='')

    class Meta:
        model = Refund
        fields = '__all__'


class PaymentSerializer(serializers.ModelSerializer):
    received_by_name = serializers.CharField(source='received_by.full_name', read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    refunds = RefundSerializer(many=True, read_only=True)
    refunded = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = Payment
        fields = '__all__'
        # the cashier is always the signed-in user who recorded it
        read_only_fields = ['receipt_no', 'received_by']


class InvoiceSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)
    term_name = serializers.CharField(source='term.name', read_only=True)
    balance = serializers.SerializerMethodField()
    lines = InvoiceLineSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    due_now = serializers.SerializerMethodField()
    overdue_amount = serializers.SerializerMethodField()
    student_credit = serializers.SerializerMethodField()
    cancelled_by_name = serializers.CharField(source='cancelled_by.full_name', read_only=True, default='')

    class Meta:
        model = Invoice
        fields = '__all__'
        # Totals, discounts and status are worked out from the bill lines, discounts and
        # payments; a discount is given through Fee discounts (head/admin), a bill is
        # cancelled through /invoices/<id>/cancel/.
        read_only_fields = ['cancel_reason', 'cancelled_at', 'cancelled_by', 'sibling_discount',
                            'total_amount', 'discount_amount', 'amount_paid', 'created_by']

    def validate_status(self, value):
        inst = getattr(self, 'instance', None)
        if value == 'cancelled' and (inst is None or inst.status != 'cancelled'):
            raise serializers.ValidationError('Use "Cancel bill" to cancel a bill.')
        if inst is not None and inst.status == 'cancelled' and value != 'cancelled':
            raise serializers.ValidationError('A cancelled bill cannot be re-opened.')
        return value

    def get_balance(self, obj):
        return float(obj.total_amount) - float(obj.discount_amount) - float(obj.amount_paid)

    def _plan(self, obj):
        cache = self.context.setdefault('_plans', {})
        if obj.term_id not in cache:
            cache[obj.term_id] = list(FeeInstallment.objects.filter(term_id=obj.term_id))
        return cache[obj.term_id]

    def get_due_now(self, obj):
        return float(obj.due_by(plan=self._plan(obj)))

    def get_overdue_amount(self, obj):
        return float(obj.overdue_amount(plan=self._plan(obj)))

    def get_student_credit(self, obj):
        if not self.context.get('detail'):
            return None
        from billing.models import student_credit
        return float(student_credit(obj.student_id))

    def validate_status(self, v):
        if v == 'cancelled' and (not self.instance or self.instance.status != 'cancelled'):
            raise serializers.ValidationError('Use "Cancel invoice" so a reason is kept.')
        return v


class FeeDiscountSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)
    term_name = serializers.CharField(source='term.name', read_only=True)
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)

    class Meta:
        model = FeeDiscount
        fields = '__all__'
        read_only_fields = ['created_by']


class StudentFeeItemSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)
    class_name = serializers.CharField(source='student.school_class.name', read_only=True, default='')
    fee_name = serializers.CharField(source='fee_item.name', read_only=True)
    fee_amount = serializers.DecimalField(source='fee_item.amount', max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = StudentFeeItem
        fields = ('id', 'student', 'student_name', 'student_admission', 'class_name', 'fee_item', 'fee_name',
                  'fee_amount', 'created_at')

    def validate_fee_item(self, f):
        if not f.is_optional:
            raise serializers.ValidationError('Only optional fee items can be assigned to single students.')
        return f


class FeeInstallmentSerializer(serializers.ModelSerializer):
    term_name = serializers.SerializerMethodField()

    class Meta:
        model = FeeInstallment
        fields = ('id', 'term', 'term_name', 'label', 'due_date', 'percent')

    def get_term_name(self, obj):
        return str(obj.term)

    def validate(self, attrs):
        term = attrs.get('term', getattr(self.instance, 'term', None))
        pct = attrs.get('percent', getattr(self.instance, 'percent', None))
        if pct is not None and not (0 < pct <= 100):
            raise serializers.ValidationError({'percent': 'Enter a share between 1 and 100.'})
        from decimal import Decimal
        others = FeeInstallment.objects.filter(term=term)
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        if sum((o.percent for o in others), Decimal('0')) + (pct or 0) > 100:
            raise serializers.ValidationError({'percent': "This term's instalments would add up to more than 100%."})
        return attrs


class LateFeeRuleSerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    charged = serializers.IntegerField(source='charges.count', read_only=True)

    class Meta:
        model = LateFeeRule
        fields = ('id', 'name', 'kind', 'kind_display', 'value', 'grace_days', 'is_active', 'charged')

    def validate_value(self, v):
        if v < 0:
            raise serializers.ValidationError('Cannot be negative.')
        return v


class CreditEntrySerializer(serializers.ModelSerializer):
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)
    method_display = serializers.CharField(source='get_method_display', read_only=True)
    invoice_number = serializers.CharField(source='invoice.number', read_only=True, default='')
    created_by_name = serializers.CharField(source='created_by.full_name', read_only=True, default='')

    class Meta:
        model = CreditEntry
        fields = ('id', 'student', 'kind', 'kind_display', 'amount', 'method', 'method_display', 'reference',
                  'receipt_no', 'invoice', 'invoice_number', 'payment', 'note', 'created_by', 'created_by_name',
                  'created_at')
