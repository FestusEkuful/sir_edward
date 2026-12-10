"""The rules for orders: placing one, finding one, moving one to another stage.

The views (the API) and the admin call these; they hold no web code, so the staff board can
reuse them too. A problem raises OrderError with a short code the pages turn into a message.
"""
import re
from datetime import time, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from menu.models import MenuItem

from .models import Order, OrderEvent, ShopSettings

ACCURATE_METRES = 100        # a shared location this exact can stand in for a typed address
MAX_LINES = 30               # different items in one order
MAX_QTY = 20                 # of one item
REPEAT_LIMIT = 3             # orders one phone number can place...
REPEAT_WINDOW = timedelta(minutes=10)  # ...in this long
FIND_WITHIN = timedelta(days=7)        # how far back "find my order" looks
LIMITS = {'name': 80, 'phone': 30, 'address': 300, 'notes': 500}


class OrderError(Exception):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def digits(text):
    return re.sub(r'\D', '', text or '')


def _text(value):
    return value.strip() if isinstance(value, str) else ''


def _number(value):
    """A JSON number (not true/false), or None."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


# ---------------------------------------------------------------- placing an order

def place_order(data):
    """Check an order from the menu page and save it. Prices come from the menu, never from the browser.

    data: {items: [{id, qty}], how, name, phone, address, lat, lng, acc, time, notes}
    """
    if not isinstance(data, dict):
        raise OrderError('bad_request')
    how = data.get('how')
    if how not in Order.Fulfilment.values:
        raise OrderError('bad_request')

    fields = {key: _text(data.get(key)) for key in LIMITS}
    if not fields['name']:
        raise OrderError('missing_name')
    if len(digits(fields['phone'])) < 5:
        raise OrderError('missing_phone')
    if any(len(fields[key]) > limit for key, limit in LIMITS.items()):
        raise OrderError('too_long')

    # the location from "Use my current location", if it was shared and makes sense
    lat, lng, acc = _number(data.get('lat')), _number(data.get('lng')), _number(data.get('acc'))
    if None in (lat, lng, acc) or not (-90 <= lat <= 90 and -180 <= lng <= 180 and acc >= 0):
        lat = lng = acc = None
    else:
        acc = round(acc)

    if how == Order.Fulfilment.DELIVERY:
        if not fields['address'] and not (acc is not None and acc <= ACCURATE_METRES):
            raise OrderError('missing_address')
        fee = ShopSettings.load().delivery_fee
    else:
        fields['address'], lat, lng, acc, fee = '', None, None, None, Decimal('0')

    wanted = data.get('time')
    wanted_time = None
    if isinstance(wanted, str) and re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', wanted):
        wanted_time = time(int(wanted[:2]), int(wanted[3:]))

    lines = _lines(data.get('items'))

    recent = Order.objects.filter(phone=fields['phone'], created_at__gte=timezone.now() - REPEAT_WINDOW).count()
    if recent >= REPEAT_LIMIT:
        raise OrderError('too_many_orders')

    menu = MenuItem.objects.select_related('category').in_bulk(list(lines), field_name='slug')
    priced = []
    for slug, qty in lines.items():
        item = menu.get(slug)
        if item is None or not item.on_menu or not item.can_order:
            raise OrderError('unknown_item')
        if not 1 <= qty <= MAX_QTY:
            raise OrderError('bad_quantity')
        priced.append((item, qty))

    subtotal = sum((item.price * qty for item, qty in priced), Decimal('0'))
    with transaction.atomic():
        order = Order.objects.create(
            fulfilment=how, customer_name=fields['name'], phone=fields['phone'], address=fields['address'],
            lat=lat, lng=lng, location_accuracy=acc, wanted_time=wanted_time, notes=fields['notes'],
            subtotal=subtotal, delivery_fee=fee, total=subtotal + fee)
        order.items.bulk_create([
            order.items.model(order=order, menu_item=item, name=item.name, unit_price=item.price, qty=qty)
            for item, qty in priced])
        OrderEvent.objects.create(order=order, status=Order.Status.NEW)
    return order


def _lines(items):
    """{slug: quantity} in the order the customer added them; the same item twice is added together."""
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINES:
        raise OrderError('no_items')
    lines = {}
    for line in items:
        if not isinstance(line, dict) or not isinstance(line.get('id'), str):
            continue
        qty = line.get('qty')
        if isinstance(qty, str) and re.fullmatch(r'\d{1,2}', qty):
            qty = int(qty)
        if not isinstance(qty, int) or isinstance(qty, bool) or not 0 <= qty <= 99:
            continue  # not a quantity at all: skip the line
        lines[line['id']] = lines.get(line['id'], 0) + qty
    lines = {slug: qty for slug, qty in lines.items() if qty}
    if not lines:
        raise OrderError('no_items')
    return lines


# ---------------------------------------------------------------- finding and showing an order

def find_order(number, phone):
    """The order with this number placed with this phone in the last 7 days, or None.

    Phone numbers are compared by their last 9 digits, so "024 123 4567" and "+233 24 123 4567" match.
    """
    wanted = digits(phone)
    if len(wanted) < 7 or not isinstance(number, int) or isinstance(number, bool):
        return None
    order = Order.objects.filter(pk=number, created_at__gte=timezone.now() - FIND_WITHIN).first()
    if order and digits(order.phone)[-9:] == wanted[-9:]:
        return order
    return None


def for_customer(order):
    """What the tracking page shows: no phone number, no exact location."""
    return {
        'number': order.number,
        'status': order.status,
        'how': order.fulfilment,
        'name': order.customer_name,
        'address': order.address,
        'has_location': order.lat is not None,
        'time': order.wanted_time.strftime('%H:%M') if order.wanted_time else None,
        'created_at': order.created_at.isoformat(),
        'updated_at': order.updated_at.isoformat(),
        'subtotal': str(order.subtotal),
        'delivery_fee': str(order.delivery_fee),
        'total': str(order.total),
        'items': [{'name': i.name, 'qty': i.qty, 'price': str(i.unit_price)} for i in order.items.all()],
        'events': [{'status': e.status, 'at': e.at.isoformat()} for e in order.events.all()],
    }


# ---------------------------------------------------------------- moving an order along (staff)

def set_status(order, status, user=None, allowed=None):
    """Move an order to another stage and log who did it. Doing what's already done changes nothing.

    allowed: optional check, given the order as it is now (locked, so nobody can change it meanwhile),
    that says whether this move may be made. The staff board passes the person's role rules, so a
    tap on an order someone else has just moved on is refused rather than undoing their change.
    """
    if status not in Order.Status.values:
        raise OrderError('bad_status')
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order.pk)  # one change at a time
        if status == Order.Status.OUT_FOR_DELIVERY and order.fulfilment != Order.Fulfilment.DELIVERY:
            raise OrderError('bad_status')
        if order.status == status:
            return order  # someone else got there first
        if allowed and not allowed(order):
            raise OrderError('not_allowed')
        order.status = status
        order.save(update_fields=['status', 'updated_at'])
        OrderEvent.objects.create(order=order, status=status, by=user,
                                  by_name=(user.get_full_name() or user.get_username()) if user else '')
    return order
