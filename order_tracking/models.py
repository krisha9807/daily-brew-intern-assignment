from django.db import models


class Order(models.Model):
    STATUS_PACKED = 'packed'
    STATUS_SHIPPED = 'shipped'
    STATUS_DELIVERED = 'delivered'
    STATUS_RETURNED = 'returned'

    STATUS_CHOICES = [
        (STATUS_PACKED, 'Packed'),
        (STATUS_SHIPPED, 'Shipped'),
        (STATUS_DELIVERED, 'Delivered'),
        (STATUS_RETURNED, 'Returned'),
    ]

    order_id = models.CharField(max_length=32, unique=True, db_index=True)
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=20, db_index=True)
    customer_email = models.EmailField(blank=True, default='')
    items_summary = models.CharField(max_length=255)
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    courier = models.CharField(max_length=80, blank=True, default='')
    awb = models.CharField(max_length=64, blank=True, default='', db_index=True)
    order_date = models.DateField()
    shipped_date = models.DateField(null=True, blank=True)
    delivered_date = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-order_date', '-id']
        indexes = [
            models.Index(fields=['customer_phone'], name='order_customer_phone_idx'),
            models.Index(fields=['order_id'], name='order_id_idx'),
            models.Index(fields=['awb'], name='order_awb_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.order_id} ({self.customer_phone} - {self.status})'


class Ticket(models.Model):
    STATUS_OPEN = 'open'
    STATUS_IN_PROGRESS = 'in_progress'
    STATUS_RESOLVED = 'resolved'
    STATUS_CLOSED = 'closed'

    STATUS_CHOICES = [
        (STATUS_OPEN, 'Open'),
        (STATUS_IN_PROGRESS, 'In Progress'),
        (STATUS_RESOLVED, 'Resolved'),
        (STATUS_CLOSED, 'Closed'),
    ]

    ticket_id = models.CharField(max_length=32, unique=True)
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='tickets',
    )
    customer_phone = models.CharField(max_length=20, db_index=True)
    subject = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_OPEN)
    created_at = models.DateTimeField()

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [
            models.Index(fields=['customer_phone'], name='ticket_customer_phone_idx'),
        ]

    def __str__(self) -> str:
        return f'{self.ticket_id} ({self.customer_phone} - {self.status})'
