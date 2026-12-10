"""Orders in the admin panel. Orders come from customers, so nothing here edits them: stages change
through the actions ("Move to Confirmed" and so on), which log who made each change, and the
delivery fee is under Shop settings. The staff board (phase 3) will be the everyday tool."""
from django.contrib import admin, messages
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html

from . import services
from .models import Order, OrderEvent, OrderItem, ShopSettings


@admin.register(ShopSettings)
class ShopSettingsAdmin(admin.ModelAdmin):
    """One row only: the list goes straight to it, and it can't be added to or deleted."""
    def changelist_view(self, request, extra_context=None):
        return redirect(reverse('admin:orders_shopsettings_change', args=[ShopSettings.load().pk]))

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class OrderItemInline(ReadOnlyInline):
    model = OrderItem
    fields = ('qty', 'name', 'unit_price', 'line_total')
    readonly_fields = fields


class OrderEventInline(ReadOnlyInline):
    model = OrderEvent
    verbose_name_plural = 'history'
    fields = ('status', 'at', 'by_name')
    readonly_fields = fields


def _move_to(status):
    """An admin action that moves the ticked orders to `status`."""
    def action(modeladmin, request, queryset):
        moved, refused = 0, []
        for order in queryset:
            try:
                services.set_status(order, status, request.user)
                moved += 1
            except services.OrderError:
                refused.append(f'#{order.number}')
        if moved:
            modeladmin.message_user(request, f'{moved} moved to {Order.Status(status).label}.')
        if refused:
            modeladmin.message_user(request, f'Not moved (collection orders can\'t go out for delivery): {", ".join(refused)}.', messages.WARNING)
    action.__name__ = f'move_to_{status}'
    action.short_description = f'Move to {Order.Status(status).label}'
    return action


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('number_col', 'created_at', 'customer_name', 'fulfilment', 'status', 'total')
    list_display_links = ('number_col', 'customer_name')
    list_filter = ('status', 'fulfilment', 'created_at')
    date_hierarchy = 'created_at'
    search_fields = ('customer_name', 'phone')
    inlines = (OrderItemInline, OrderEventInline)
    actions = [_move_to(s) for s in Order.Status.values]
    fieldsets = (
        (None, {'fields': ('number_col', 'status', 'fulfilment', 'created_at', 'wanted_time')}),
        ('Customer', {'fields': ('customer_name', 'phone', 'address', 'map_link', 'notes')}),
        ('Money', {'fields': ('subtotal', 'delivery_fee', 'total')}),
    )
    readonly_fields = ('number_col', 'status', 'fulfilment', 'created_at', 'wanted_time', 'customer_name', 'phone',
                       'address', 'map_link', 'notes', 'subtotal', 'delivery_fee', 'total')

    def has_add_permission(self, request):
        return False  # orders come from the menu page

    @admin.display(description='Order', ordering='id')
    def number_col(self, obj):
        return f'#{obj.number}'

    @admin.display(description='Location')
    def map_link(self, obj):
        if not obj.map_url:
            return '—'
        return format_html('<a href="{}" target="_blank" rel="noopener">Open in Google Maps</a> (to within {} m)', obj.map_url, obj.location_accuracy)

    def get_search_results(self, request, queryset, search_term):
        """Searching for a number also finds that order ("1042" or "#1042")."""
        results, duplicates = super().get_search_results(request, queryset, search_term)
        number = search_term.strip().lstrip('#')
        if number.isdigit():
            results |= queryset.filter(pk=int(number))
        return results, duplicates
