"""Orders: what customers order on the menu page, and every change of stage after that."""
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class ShopSettings(models.Model):
    """One row only: the settings orders use. Edited in the admin under Orders > Shop settings."""
    delivery_fee = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal('3.50'),
        validators=[MinValueValidator(Decimal('0'))], help_text='Added to every delivery order.')

    class Meta:
        verbose_name = verbose_name_plural = 'shop settings'

    def __str__(self):
        return 'Shop settings'

    def save(self, *args, **kwargs):
        self.pk = 1  # there is only ever one
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'New'
        CONFIRMED = 'confirmed', 'Confirmed'
        PREPARING = 'preparing', 'Preparing'
        READY = 'ready', 'Ready'
        OUT_FOR_DELIVERY = 'out_for_delivery', 'Out for delivery'
        COMPLETED = 'completed', 'Completed'
        CANCELLED = 'cancelled', 'Cancelled'

    class Fulfilment(models.TextChoices):
        DELIVERY = 'delivery', 'Delivery'
        COLLECTION = 'collection', 'Collection'

    class Channel(models.TextChoices):
        """How the order reached us: the menu page, or staff taking it on the phone or at the counter."""
        ONLINE = 'online', 'Online'
        PHONE = 'phone', 'Phone'
        WALK_IN = 'walk_in', 'Walk-in'

    # the id is the order number customers see; numbering starts at 1001 (migration 0002)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False,
        help_text='The private part of the customer\'s tracking link.')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    fulfilment = models.CharField(max_length=12, choices=Fulfilment.choices)
    channel = models.CharField(max_length=10, choices=Channel.choices, default=Channel.ONLINE, db_index=True)

    customer_name = models.CharField(max_length=80)
    phone = models.CharField(max_length=30, blank=True, db_index=True,
        help_text='Empty only for walk-in customers who didn\'t give one.')
    address = models.CharField(max_length=300, blank=True)
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)
    location_accuracy = models.PositiveIntegerField(null=True, blank=True, help_text='Metres.')
    wanted_time = models.TimeField(null=True, blank=True, help_text='Empty: as soon as possible.')
    notes = models.CharField(max_length=500, blank=True)

    subtotal = models.DecimalField(max_digits=8, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=6, decimal_places=2)
    total = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'Order #{self.number}'

    @property
    def number(self):
        return self.id

    @property
    def map_url(self):
        if self.lat is None or self.lng is None:
            return ''
        return f'https://www.google.com/maps/search/?api=1&query={self.lat:.6f},{self.lng:.6f}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    # if the dish is later deleted from the menu, the order keeps its name and price below
    menu_item = models.ForeignKey('menu.MenuItem', on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    name = models.CharField(max_length=80, help_text='As it was when ordered.')
    unit_price = models.DecimalField(max_digits=7, decimal_places=2, help_text='As it was when ordered.')
    qty = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(20)])

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.qty} × {self.name}'

    @property
    def line_total(self):
        return self.unit_price * self.qty


class OrderEvent(models.Model):
    """Every change of stage: when, and who made it (empty: the customer placed the order)."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='events')
    status = models.CharField(max_length=20, choices=Order.Status.choices)
    at = models.DateTimeField(auto_now_add=True)
    by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    by_name = models.CharField(max_length=150, blank=True, help_text='Kept even if the account is later deleted.')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.get_status_display()} at {self.at:%H:%M}'
