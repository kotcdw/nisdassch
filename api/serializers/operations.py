from rest_framework import serializers

from operations.models import (
    BoardingAllocation, BoardingHouse, InventoryItem, LibraryBook, LibraryLoan, StockMovement,
    TransportAssignment, TransportRoute,
)


class LibraryBookSerializer(serializers.ModelSerializer):
    class Meta:
        model = LibraryBook
        fields = '__all__'

    def validate(self, attrs):
        instance = self.instance
        total = attrs.get('total_copies', getattr(instance, 'total_copies', 1))
        available = attrs.get('available_copies', getattr(instance, 'available_copies', total))
        if available > total:
            raise serializers.ValidationError({'available_copies': 'Available copies cannot exceed total copies.'})
        return attrs


class InventoryItemSerializer(serializers.ModelSerializer):
    low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = InventoryItem
        fields = '__all__'


class LibraryLoanSerializer(serializers.ModelSerializer):
    book_title = serializers.CharField(source='book.title', read_only=True)
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = LibraryLoan
        fields = '__all__'


class StockMovementSerializer(serializers.ModelSerializer):
    item_name = serializers.CharField(source='item.name', read_only=True)
    kind_display = serializers.CharField(source='get_kind_display', read_only=True)

    class Meta:
        model = StockMovement
        fields = '__all__'
        read_only_fields = ['created_by']


class TransportRouteSerializer(serializers.ModelSerializer):
    riders = serializers.SerializerMethodField()

    class Meta:
        model = TransportRoute
        fields = '__all__'

    def get_riders(self, obj):
        return obj.assignments.filter(is_active=True).count()


class TransportAssignmentSerializer(serializers.ModelSerializer):
    route_name = serializers.CharField(source='route.name', read_only=True)
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)

    class Meta:
        model = TransportAssignment
        fields = '__all__'

    def validate(self, attrs):
        route = attrs.get('route', getattr(self.instance, 'route', None))
        active = attrs.get('is_active', getattr(self.instance, 'is_active', True))
        if route and active and route.capacity:
            taken = route.assignments.filter(is_active=True).exclude(pk=getattr(self.instance, 'pk', None)).count()
            if taken >= route.capacity:
                raise serializers.ValidationError({'route': f'{route.name} is full ({route.capacity} seats).'})
        return attrs


class BoardingHouseSerializer(serializers.ModelSerializer):
    occupants = serializers.SerializerMethodField()

    class Meta:
        model = BoardingHouse
        fields = '__all__'

    def get_occupants(self, obj):
        return obj.allocations.filter(is_active=True).count()


class BoardingAllocationSerializer(serializers.ModelSerializer):
    house_name = serializers.CharField(source='house.name', read_only=True)
    student_name = serializers.CharField(source='student.full_name', read_only=True)
    student_admission = serializers.CharField(source='student.admission_no', read_only=True)

    class Meta:
        model = BoardingAllocation
        fields = '__all__'

    def validate(self, attrs):
        house = attrs.get('house', getattr(self.instance, 'house', None))
        active = attrs.get('is_active', getattr(self.instance, 'is_active', True))
        if house and active and house.capacity:
            taken = house.allocations.filter(is_active=True).exclude(pk=getattr(self.instance, 'pk', None)).count()
            if taken >= house.capacity:
                raise serializers.ValidationError({'house': f'{house.name} is full ({house.capacity} beds).'})
        return attrs
