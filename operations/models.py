"""Non-academic school operations — library, transport, boarding and inventory."""
from django.db import models
from django.utils import timezone


class LibraryBook(models.Model):
    title = models.CharField(max_length=180)
    author = models.CharField(max_length=120, blank=True)
    isbn = models.CharField(max_length=32, blank=True)
    category = models.CharField(max_length=60, blank=True)
    total_copies = models.PositiveSmallIntegerField(default=1)
    available_copies = models.PositiveSmallIntegerField(default=1)
    shelf_location = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['title']

    def __str__(self):
        return self.title


class TransportRoute(models.Model):
    name = models.CharField(max_length=120)
    driver_name = models.CharField(max_length=120, blank=True)
    driver_phone = models.CharField(max_length=24, blank=True)
    vehicle_registration = models.CharField(max_length=40, blank=True)
    capacity = models.PositiveSmallIntegerField(default=0)
    fee_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class BoardingHouse(models.Model):
    class Gender(models.TextChoices):
        BOYS = 'boys', 'Boys'
        GIRLS = 'girls', 'Girls'
        MIXED = 'mixed', 'Mixed'

    name = models.CharField(max_length=120)
    gender = models.CharField(max_length=10, choices=Gender.choices, default=Gender.MIXED)
    house_master = models.CharField(max_length=120, blank=True)
    capacity = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class InventoryItem(models.Model):
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=60, blank=True)
    quantity = models.PositiveIntegerField(default=0)
    unit = models.CharField(max_length=20, default='pcs')
    reorder_level = models.PositiveIntegerField(default=0)
    location = models.CharField(max_length=80, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

    @property
    def low_stock(self):
        return self.reorder_level > 0 and self.quantity <= self.reorder_level


class LibraryLoan(models.Model):
    book = models.ForeignKey(LibraryBook, on_delete=models.PROTECT, related_name='loans')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='library_loans')
    borrowed_on = models.DateField(default=timezone.localdate)
    due_on = models.DateField()
    returned_on = models.DateField(null=True, blank=True)
    fine_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    notes = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ['-borrowed_on', '-id']

    def __str__(self):
        return f'{self.book} → {self.student}'

    @property
    def is_overdue(self):
        from django.utils import timezone
        return self.returned_on is None and self.due_on < timezone.localdate()


class TransportAssignment(models.Model):
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name='assignments')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='transport_assignments')
    stop_name = models.CharField(max_length=120, blank=True)
    pickup_time = models.TimeField(null=True, blank=True)
    dropoff_time = models.TimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['route__name', 'student__full_name']
        constraints = [models.UniqueConstraint(fields=['route', 'student'], name='uniq_transport_assignment')]

    def __str__(self):
        return f'{self.student} · {self.route}'


class BoardingAllocation(models.Model):
    house = models.ForeignKey(BoardingHouse, on_delete=models.CASCADE, related_name='allocations')
    student = models.ForeignKey('students.Student', on_delete=models.CASCADE, related_name='boarding_allocations')
    bed_no = models.CharField(max_length=20, blank=True)
    allocated_on = models.DateField(default=timezone.localdate)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['house__name', 'student__full_name']
        constraints = [models.UniqueConstraint(fields=['house', 'student'], name='uniq_boarding_allocation')]

    def __str__(self):
        return f'{self.student} · {self.house}'


class StockMovement(models.Model):
    class Kind(models.TextChoices):
        IN = 'in', 'Stock in'
        OUT = 'out', 'Stock out'
        ADJUST = 'adjust', 'Adjustment'

    item = models.ForeignKey(InventoryItem, on_delete=models.CASCADE, related_name='movements')
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.IN)
    quantity = models.PositiveIntegerField(default=0)
    reference = models.CharField(max_length=80, blank=True)
    note = models.CharField(max_length=240, blank=True)
    created_by = models.ForeignKey('accounts.User', on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.get_kind_display()} · {self.item} · {self.quantity}'
