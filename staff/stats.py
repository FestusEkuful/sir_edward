"""The numbers on the manager's dashboard (/staff/dashboard/).

Everything is worked out from the orders themselves: nothing extra is stored. "Takings" means
the totals of completed orders (delivered or collected); cancelled orders count for nothing.
A period runs from the start of its first day (or month, for 12 months) in the restaurant's
time zone to now, and is compared with the same stretch of time just before it (today so far
against yesterday up to the same time, and so on).
"""
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from decimal import ROUND_CEILING, Decimal

from django.db.models import F, Max, Sum
from django.utils import timezone

from menu.models import MenuItem
from orders.models import Order, OrderEvent, OrderItem
from orders.services import digits

S = Order.Status
PERIODS = {  # key: label
    'today': 'Today',
    '7d': 'Last 7 days',
    '30d': 'Last 30 days',
    '12m': 'Last 12 months',
}
SHORT = {'today': 'Today', '7d': 'This week', '30d': 'This month', '12m': 'This year'}
COMPARED_WITH = {'today': 'yesterday', '7d': 'the week before', '30d': 'the month before', '12m': 'the year before'}
DEFAULT_PERIOD = 'today'
TOP_DISHES = 6
RECENT = 6
MENU_TILES = 4


def period_window(key, now=None):
    now = now or timezone.now()
    today = timezone.localdate(now)
    if key == '12m':
        month = today.month - 11
        first_day = today.replace(year=today.year - (1 if month < 1 else 0), month=month % 12 or 12, day=1)
    else:
        first_day = today - timedelta(days={'today': 0, '7d': 6, '30d': 29}[key])
    return timezone.make_aware(datetime.combine(first_day, time.min)), now


def dashboard(key, now=None):
    start, end = period_window(key, now)
    days = {'today': 1, '7d': 7, '30d': 30}.get(key)
    shift = timedelta(days=days) if days else timedelta(days=365)
    current = _figures(start, end)
    before = _figures(start - shift, end - shift)
    return {
        'period': key,
        'period_label': PERIODS[key],
        'period_short': SHORT[key],
        'compared_with': COMPARED_WITH[key],
        'periods': list(PERIODS.items()),
        'live': live_counts(),
        'pipeline': pipeline(now),
        'figures': current,
        'deltas': {k: _delta(current[k], before[k]) for k in ('takings', 'orders', 'average', 'customers')},
        'chart': _chart(key, start, end),
        'channels': _channels(start, end),
        'top_dishes': _top_dishes(start, end),
        'recent': recent_activity(),
        'menu_tiles': menu_tiles(),
    }


def live_counts():
    """What's happening right now, whatever the period."""
    counts = Counter(Order.objects.exclude(status__in=[S.COMPLETED, S.CANCELLED]).values_list('status', flat=True))
    return {
        'new': counts[S.NEW],
        'kitchen': counts[S.CONFIRMED] + counts[S.PREPARING],
        'ready': counts[S.READY],
        'on_the_road': counts[S.OUT_FOR_DELIVERY],
    }


def pipeline(now=None):
    """Today's orders by where they are: waiting to be confirmed, in progress, completed.
    Each with its share of everything placed today (cancelled orders left out)."""
    start, end = period_window('today', now)
    today = Order.objects.filter(created_at__gte=start, created_at__lt=end).exclude(status=S.CANCELLED)
    counts = Counter(today.values_list('status', flat=True))
    total = sum(counts.values())
    waiting = counts[S.NEW]
    completed = counts[S.COMPLETED]
    moving = total - waiting - completed
    share = lambda n: round(n / total * 100) if total else 0
    return {
        'total': total,
        'cards': [
            {'key': 'waiting', 'label': 'Waiting to confirm', 'n': waiting, 'pct': share(waiting), 'icon': 'orders'},
            {'key': 'moving', 'label': 'Orders in progress', 'n': moving, 'pct': share(moving), 'icon': 'kitchen'},
            {'key': 'done', 'label': 'Completed today', 'n': completed, 'pct': share(completed), 'icon': 'check'},
        ],
    }


def _figures(start, end):
    placed = Order.objects.filter(created_at__gte=start, created_at__lt=end)
    kept = placed.exclude(status=S.CANCELLED)
    completed = placed.filter(status=S.COMPLETED)
    takings = completed.aggregate(t=Sum('total'))['t'] or Decimal('0')
    n_completed = completed.count()
    phones = {digits(p)[-9:] for p in kept.values_list('phone', flat=True) if digits(p)}
    return {
        'takings': takings,
        'orders': kept.count(),
        'completed': n_completed,
        'cancelled': placed.filter(status=S.CANCELLED).count(),
        'average': (takings / n_completed).quantize(Decimal('0.01')) if n_completed else None,
        'customers': len(phones),
        'prep_minutes': _prep_minutes(placed),
    }


def _prep_minutes(orders):
    """Average minutes from Confirmed to Ready, over orders that got that far. None if none did."""
    firsts = defaultdict(dict)
    events = (OrderEvent.objects.filter(order__in=orders, status__in=[S.CONFIRMED, S.READY])
              .order_by('id').values_list('order_id', 'status', 'at'))
    for order_id, status, at in events:
        firsts[order_id].setdefault(status, at)  # the first time it reached each stage
    spans = [(f[S.READY] - f[S.CONFIRMED]).total_seconds() / 60
             for f in firsts.values() if S.CONFIRMED in f and S.READY in f and f[S.READY] >= f[S.CONFIRMED]]
    return round(sum(spans) / len(spans)) if spans else None


def _delta(now, before):
    """The change against the period before, as a whole-number percentage. None: nothing to compare."""
    if now is None or not before:
        return None
    return round((Decimal(now) - Decimal(before)) / Decimal(before) * 100)


def _chart(key, start, end):
    """Takings, orders and items sold in each hour (today), day (7 or 30 days) or month (12 months).
    The last bar is the one happening now: the dashboard shows its figures without a hover."""
    rows = (Order.objects.filter(created_at__gte=start, created_at__lt=end, status=S.COMPLETED)
            .annotate(n_items=Sum('items__qty')).values_list('created_at', 'total', 'n_items'))
    by = {'today': 'hour', '12m': 'month'}.get(key, 'day')
    sums, counts, items = defaultdict(Decimal), Counter(), Counter()
    for created, total, n_items in rows:
        local = timezone.localtime(created)
        slot = local.hour if by == 'hour' else (local.year, local.month) if by == 'month' else local.date()
        sums[slot] += total
        counts[slot] += 1
        items[slot] += n_items or 0

    if by == 'hour':
        now_hour = timezone.localtime(end).hour
        first = min([now_hour - 7, *sums]) if sums else now_hour - 7
        slots = list(range(max(0, first), now_hour + 1))
        label = lambda h: f'{h:02d}:00'
        short = lambda h: f'{h:02d}'
    elif by == 'month':
        first = timezone.localdate(start)
        slots = [((first.year * 12 + first.month - 1 + i) // 12, (first.month - 1 + i) % 12 + 1) for i in range(12)]
        label = lambda ym: datetime(ym[0], ym[1], 1).strftime('%B %Y')
        short = lambda ym: datetime(ym[0], ym[1], 1).strftime('%b')
    else:
        first_day = timezone.localdate(start)
        slots = [first_day + timedelta(days=i) for i in range((timezone.localdate(end) - first_day).days + 1)]
        label = lambda d: d.strftime('%a %d %b').replace(' 0', ' ')
        short = (lambda d: d.strftime('%a')) if len(slots) <= 7 else (lambda d: str(d.day))

    scale, step = _scale(max([sums[s] for s in slots] + [Decimal('0')]))
    every = 5 if len(slots) > 14 else 1  # with 30 bars, every fifth day is named under the axis
    bars = [{
        'label': label(s), 'short': short(s), 'takings': sums[s], 'orders': counts[s], 'items': items[s],
        'pct': round(float(sums[s] / scale * 100), 2),
        'show_label': i % every == 0 or i == len(slots) - 1,
        'current': i == len(slots) - 1,
    } for i, s in enumerate(slots)]
    return {
        'bars': bars,
        'current': bars[-1],
        'ticks': [{'value': step * i, 'label': _compact(step * i)} for i in range(int(scale / step), -1, -1)],
        'by': by,
        'total': sum(sums.values(), Decimal('0')),
    }


def _scale(value):
    """(top of the scale, gap between gridlines): round numbers, at most 5 gaps, top >= value."""
    if value <= 0:
        return Decimal('100'), Decimal('25')
    raw = value / 4
    step = Decimal(10) ** (len(str(int(raw))) - 1) if raw >= 1 else Decimal('0.5')
    for m in (1, 2, 5, 10):
        if step * m >= raw:
            step *= m
            break
    gaps = (value / step).to_integral_value(rounding=ROUND_CEILING)
    return step * gaps, step


def _compact(value):
    """1500 -> "$1.5k", 800 -> "$800", 2.5 -> "$2.5": short labels for the chart's axis."""
    if value >= 1000:
        k = value / 1000
        return f'${k.normalize():f}k' if k == k.to_integral_value() else f'${k:.1f}k'
    return f'${value.normalize():f}' if value != value.to_integral_value() else f'${int(value)}'


def _channels(start, end):
    """How orders reached us, and how they left, as counts and shares."""
    kept = Order.objects.filter(created_at__gte=start, created_at__lt=end).exclude(status=S.CANCELLED)
    total = kept.count()

    def rows(field, choices):
        counts = Counter(kept.values_list(field, flat=True))
        return [{'label': label, 'n': counts[value], 'pct': round(counts[value] / total * 100) if total else 0}
                for value, label in choices]

    return {'total': total, 'channel': rows('channel', Order.Channel.choices),
            'fulfilment': rows('fulfilment', Order.Fulfilment.choices)}


def _photo(item):
    return item.photo.url if item is not None and item.photo else ''


def _top_dishes(start, end):
    lines = list(OrderItem.objects
                 .filter(order__created_at__gte=start, order__created_at__lt=end)
                 .exclude(order__status=S.CANCELLED)
                 .values('name')
                 .annotate(sold=Sum('qty'), takings=Sum(F('qty') * F('unit_price')), item=Max('menu_item'))
                 .order_by('-sold', 'name')[:TOP_DISHES])
    photos = MenuItem.objects.in_bulk([line['item'] for line in lines if line['item']])
    most = lines[0]['sold'] if lines else 0
    for line in lines:
        line['pct'] = round(line['sold'] / most * 100) if most else 0
        line['photo'] = _photo(photos.get(line['item']))
    return lines


EVENT_WORDS = {
    S.CONFIRMED: 'Order confirmed', S.PREPARING: 'Cooking started', S.READY: 'Ready',
    S.OUT_FOR_DELIVERY: 'Out for delivery', S.CANCELLED: 'Order cancelled',
}


def recent_activity():
    """The latest changes to any order: what happened, the order, how long it had been waiting."""
    events = list(OrderEvent.objects.select_related('order').order_by('-id')[:RECENT])
    first_items = {}
    for line in (OrderItem.objects.filter(order__in={e.order_id for e in events})
                 .select_related('menu_item').order_by('order_id', 'id')):
        first_items.setdefault(line.order_id, line)
    found = []
    for e in events:
        o, line = e.order, first_items.get(e.order_id)
        if e.status == S.NEW:
            what = 'New order online' if o.channel == Order.Channel.ONLINE else f'{o.get_channel_display()} order taken'
        elif e.status == S.COMPLETED:
            what = 'Delivered' if o.fulfilment == Order.Fulfilment.DELIVERY else 'Collected'
        else:
            what = EVENT_WORDS[e.status]
        found.append({
            'what': what, 'status': e.status, 'status_label': Order.Status(e.status).label,
            'number': o.number, 'total': o.total, 'customer': o.customer_name, 'by': e.by_name,
            'at': e.at, 'waited': max(0, round((e.at - o.created_at).total_seconds() / 60)),
            'photo': _photo(line.menu_item) if line else '', 'dish': line.name if line else '',
        })
    return found


def menu_tiles():
    """A few dishes for the dashboard's menu column: sold-out ones first (so they're seen), then
    those on the homepage, then the rest; only ones with a photo."""
    items = (MenuItem.objects.listed().exclude(photo='')
             .order_by('available', '-featured', 'category__position', 'position'))[:MENU_TILES]
    return [{'name': i.name, 'category': i.category.name, 'photo': i.photo.url, 'style': i.photo_style,
             'state': 'Sold out' if not i.available else 'Available'} for i in items]
