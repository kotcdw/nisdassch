from django.contrib import admin

from .models import BoardingHouse, InventoryItem, LibraryBook, TransportRoute


@admin.register(LibraryBook)
class LibraryBookAdmin(admin.ModelAdmin):
    list_display = ('title', 'author', 'category', 'total_copies', 'available_copies', 'is_active')
    search_fields = ('title', 'author', 'isbn')
    list_filter = ('category', 'is_active')


@admin.register(TransportRoute)
class TransportRouteAdmin(admin.ModelAdmin):
    list_display = ('name', 'driver_name', 'vehicle_registration', 'capacity', 'fee_amount', 'is_active')
    search_fields = ('name', 'driver_name', 'vehicle_registration')
    list_filter = ('is_active',)


@admin.register(BoardingHouse)
class BoardingHouseAdmin(admin.ModelAdmin):
    list_display = ('name', 'gender', 'house_master', 'capacity', 'is_active')
    search_fields = ('name', 'house_master')
    list_filter = ('gender', 'is_active')


@admin.register(InventoryItem)
class InventoryItemAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'quantity', 'unit', 'reorder_level', 'location', 'is_active')
    search_fields = ('name', 'category', 'location')
    list_filter = ('category', 'is_active')
