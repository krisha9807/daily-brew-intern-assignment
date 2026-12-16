from django.contrib import admin

from .models import Order, Ticket


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('order_id', 'customer_name', 'customer_phone', 'status', 'courier', 'awb', 'order_date')
    search_fields = ('order_id', 'customer_phone', 'awb', 'customer_name')
    list_filter = ('status', 'courier')


@admin.register(Ticket)
class TicketAdmin(admin.ModelAdmin):
    list_display = ('ticket_id', 'customer_phone', 'order', 'status', 'subject', 'created_at')
    search_fields = ('ticket_id', 'customer_phone', 'subject')
    list_filter = ('status',)
