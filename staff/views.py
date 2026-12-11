"""The staff screens (/staff/...), their sign-in page, and the JSON API their scripts call.

Screens: which ones a person can open depends on their roles (PAGES in staff/roles.py). Each
view checks that itself, so hiding a link in the sidebar is never the only thing in the way.

    /staff/              sends each person to their first screen
    /staff/dashboard/    manager: today's numbers                       (stats.py)
    /staff/orders/       front of house: every order in progress, by stage
    /staff/new-order/    front of house: take a phone or walk-in order
    /staff/kitchen/      kitchen: what to cook
    /staff/deliveries/   drivers: what to take out
    /staff/history/      manager: every order, searchable, as a table or a CSV file

API:
    GET  /staff/api/orders/?since=<ISO time>   orders in progress, plus those finished since then
    POST /staff/api/orders/<id>/status/        {status} -> the order as it is now | 403 not_allowed
    POST /staff/api/orders/new/                a phone or walk-in order -> 201 the order | 400 {error}

Each order says which stages the signed-in person may move it to ("moves", from staff/roles.py);
moving one checks that again on the server. Customers' phone numbers and addresses are only sent
to those who need them (roles.sees_contact).
"""
import csv
import functools
import json
from datetime import datetime, time

from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from menu.models import MenuItem
from orders import services
from orders.models import Order, ShopSettings

from . import stats
from .roles import (MANAGER, PAGES, ROLES, allowed_moves, is_staff_member, may_open,
                    pages_for, roles_of, sees_contact)

FINISHED = [Order.Status.COMPLETED, Order.Status.CANCELLED]
HISTORY_PER_PAGE = 25


class StaffLoginView(auth_views.LoginView):
    template_name = 'staff/login.html'
    redirect_authenticated_user = True


def _name(user):
    return user.get_full_name() or user.get_username()


# ---------------------------------------------------------------- the screens

def staff_page(page):
    """For a screen: signed in, on the staff team, and with a role that opens this screen."""
    def decorate(view):
        @functools.wraps(view)
        @login_required
        @ensure_csrf_cookie  # the screens post to the API, which needs Django's CSRF cookie
        def wrapper(request, *args, **kwargs):
            if not is_staff_member(request.user):
                # signed in, but with no role: say so instead of showing an empty screen
                return render(request, 'staff/login.html', {'not_staff': True}, status=403)
            if not may_open(request.user, page):
                return render(request, 'staff/not_yours.html', _shell(request, None), status=403)
            return view(request, *args, **kwargs)
        return wrapper
    return decorate


def _shell(request, current, **context):
    """What every screen's frame needs: the sidebar's links for this person, and who they are."""
    user = request.user
    mine = set(pages_for(user))
    nav = [{'name': name, 'label': label, 'url': reverse(name), 'current': name == current}
           for name, label, _ in PAGES if name in mine]
    roles = sorted(roles_of(user), key=ROLES.index)
    # the bell in the header: orders waiting to be confirmed, for those who confirm them
    confirms = 'staff-orders-board' in mine
    return {
        'nav': nav,
        'bell_count': Order.objects.filter(status=Order.Status.NEW).count() if confirms else None,
        'staff_name': _name(user),
        'roles': roles,
        'role_line': 'Owner' if user.is_superuser else ', '.join(roles),
        'is_manager': MANAGER in roles,
        **context,
    }


@login_required
def home(request):
    """/staff/: straight to this person's first screen."""
    pages = pages_for(request.user)
    if not pages:
        return render(request, 'staff/login.html', {'not_staff': True}, status=403)
    return redirect(pages[0])


# the three live boards share one page and one script; each shows its own stages
BOARDS = {
    'staff-orders-board': {
        'view': 'orders', 'title': 'Orders', 'subtitle': 'Every order in progress today',
        'tabs': [('all', 'All'), ('new', 'New'), ('confirmed', 'Confirmed'), ('preparing', 'Preparing'),
                 ('ready', 'Ready'), ('out_for_delivery', 'Out for delivery'), ('finished', 'Finished')],
    },
    'staff-kitchen': {
        'view': 'kitchen', 'title': 'Kitchen', 'subtitle': 'Tickets to cook, oldest first',
        'tabs': [('all', 'All'), ('confirmed', 'To cook'), ('preparing', 'Cooking'), ('ready', 'Ready to go')],
    },
    'staff-deliveries': {
        'view': 'deliveries', 'title': 'Deliveries', 'subtitle': 'Orders to take out',
        'tabs': [('all', 'All'), ('ready', 'To pick up'), ('out_for_delivery', 'On the road'), ('finished', 'Delivered')],
    },
}


def _board(request, page):
    return render(request, 'staff/board.html', _shell(request, page, board=BOARDS[page]))


@staff_page('staff-orders-board')
def orders_board(request):
    return _board(request, 'staff-orders-board')


@staff_page('staff-kitchen')
def kitchen(request):
    return _board(request, 'staff-kitchen')


@staff_page('staff-deliveries')
def deliveries(request):
    return _board(request, 'staff-deliveries')


@staff_page('staff-new-order')
def new_order(request):
    items = MenuItem.objects.listed()
    menu = [{
        'id': item.slug,
        'name': item.name,
        'price': str(item.price),
        'category': item.category.name,
        'photo': item.photo.url if item.photo else '',
        'available': item.available,
        'walk_in_only': not item.category.online_ordering,  # "served in the restaurant only"
    } for item in items]
    categories = list(dict.fromkeys(item['category'] for item in menu))
    return render(request, 'staff/new_order.html', _shell(
        request, 'staff-new-order', menu=menu, categories=categories,
        delivery_fee=str(ShopSettings.load().delivery_fee)))


@staff_page('staff-dashboard')
def dashboard(request):
    period = request.GET.get('period')
    if period not in stats.PERIODS:
        period = stats.DEFAULT_PERIOD
    return render(request, 'staff/dashboard.html', _shell(request, 'staff-dashboard', **stats.dashboard(period)))


# ---------------------------------------------------------------- all orders (history)

HISTORY_TABS = [('', 'All'), ('active', 'In progress'), (Order.Status.COMPLETED, 'Completed'),
                (Order.Status.CANCELLED, 'Cancelled')]
HISTORY_PERIODS = [('', 'Any time'), *stats.PERIODS.items()]


def _history_orders(request):
    """The orders the history page's filters (status tab, period, search) pick out, newest first."""
    found = Order.objects.prefetch_related('items').order_by('-id')
    tab = request.GET.get('status', '')
    if tab == 'active':
        found = found.exclude(status__in=FINISHED)
    elif tab in Order.Status.values:
        found = found.filter(status=tab)
    else:
        tab = ''
    period = request.GET.get('period', '')
    if period in stats.PERIODS:
        start, _ = stats.period_window(period)
        found = found.filter(created_at__gte=start)
    else:
        period = ''
    q = request.GET.get('q', '').strip()
    if q:
        number = q.lstrip('#')
        match = Q(customer_name__icontains=q)
        if number.isdigit():
            match |= Q(pk=int(number))
        wanted = services.digits(q)[-9:]
        if len(wanted) >= 3:
            # phone numbers are kept as typed ("024 123 4567"): allow anything between the digits
            match |= Q(phone__regex=r'\D*'.join(wanted))
        found = found.filter(match)
    return found, {'status': tab, 'period': period, 'q': q}


@staff_page('staff-history')
def history(request):
    found, filters = _history_orders(request)
    page = Paginator(found, HISTORY_PER_PAGE).get_page(request.GET.get('page'))
    query = {k: v for k, v in filters.items() if v}
    return render(request, 'staff/history.html', _shell(
        request, 'staff-history', page=page, filters=filters, tabs=HISTORY_TABS, periods=HISTORY_PERIODS,
        query=query, total=page.paginator.count))


def _cell(value):
    """A CSV cell that a spreadsheet won't run as a formula: customers type their own names and notes."""
    text = str(value)
    return "'" + text if text[:1] in ('=', '+', '-', '@', '\t', '\r') else text


@staff_page('staff-history')
def history_csv(request):
    found, _ = _history_orders(request)
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="orders-{timezone.localdate():%Y-%m-%d}.csv"'
    response.write('﻿')  # so Excel reads the file as UTF-8 (names with accents)
    out = csv.writer(response)
    out.writerow(['Order', 'Placed', 'Status', 'Channel', 'Type', 'Customer', 'Phone', 'Address',
                  'Items', 'Subtotal', 'Delivery fee', 'Total', 'Notes'])
    for o in found:
        items = '; '.join(f'{i.qty} x {i.name}' for i in o.items.all())
        out.writerow([_cell(v) for v in (
            o.number, timezone.localtime(o.created_at).strftime('%Y-%m-%d %H:%M'), o.get_status_display(),
            o.get_channel_display(), o.get_fulfilment_display(), o.customer_name, o.phone, o.address,
            items, o.subtotal, o.delivery_fee, o.total, o.notes)])
    return response


# ---------------------------------------------------------------- the API

def staff_api(view):
    """For the screens' API: JSON errors rather than a redirect to the sign-in page."""
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'signed_out'}, status=401)
        if not is_staff_member(request.user):
            return JsonResponse({'error': 'not_staff'}, status=403)
        return view(request, *args, **kwargs)
    return wrapper


def _photo(item):
    """The dish's photo for the order cards, or '' when it has none (or has left the menu)."""
    dish = item.menu_item
    return dish.photo.url if dish is not None and dish.photo else ''


def for_staff(order, user):
    contact = sees_contact(user, order)
    return {
        'id': order.id,
        'status': order.status,
        'fulfilment': order.fulfilment,
        'channel': order.channel,
        'created_at': order.created_at.isoformat(),
        'updated_at': order.updated_at.isoformat(),
        'customer_name': order.customer_name,
        'phone': order.phone if contact else None,
        'address': order.address if contact else None,
        'lat': order.lat if contact else None,
        'lng': order.lng if contact else None,
        'location_accuracy': order.location_accuracy if contact else None,
        'wanted_time': order.wanted_time.strftime('%H:%M') if order.wanted_time else None,
        'notes': order.notes,
        'subtotal': str(order.subtotal),
        'delivery_fee': str(order.delivery_fee),
        'total': str(order.total),
        'items': [{'name': i.name, 'qty': i.qty, 'price': str(i.unit_price), 'photo': _photo(i)} for i in order.items.all()],
        'events': [{'status': e.status, 'at': e.at.isoformat(), 'by': e.by_name or None} for e in order.events.all()],
        'moves': allowed_moves(user, order),
    }


def _since(request):
    """The boards show orders finished since the start of the tablet's day; they send that time."""
    since = parse_datetime(request.GET.get('since', ''))
    if since is None:
        since = datetime.combine(timezone.localdate(), time.min)
    if timezone.is_naive(since):
        since = timezone.make_aware(since)
    return since


@never_cache
@require_GET
@staff_api
def orders(request):
    found = (Order.objects.filter(~Q(status__in=FINISHED) | Q(updated_at__gte=_since(request)))
             .prefetch_related('items__menu_item', 'events').order_by('id'))
    return JsonResponse({'orders': [for_staff(o, request.user) for o in found]})


@never_cache
@require_POST
@staff_api
def move(request, pk):
    try:
        status = json.loads(request.body).get('status')
    except (ValueError, AttributeError):
        return JsonResponse({'error': 'bad_request'}, status=400)
    order = Order.objects.filter(pk=pk).first()
    if order is None:
        return JsonResponse({'error': 'not_found'}, status=404)
    try:
        services.set_status(order, status, request.user,
                            allowed=lambda current: status in allowed_moves(request.user, current))
    except services.OrderError as e:
        return JsonResponse({'error': e.code}, status=403 if e.code == 'not_allowed' else 400)
    order = Order.objects.prefetch_related('items__menu_item', 'events').get(pk=pk)
    return JsonResponse({'order': for_staff(order, request.user)})


@never_cache
@require_POST
@staff_api
def place(request):
    if not may_open(request.user, 'staff-new-order'):
        return JsonResponse({'error': 'not_allowed'}, status=403)
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'error': 'bad_request'}, status=400)
    try:
        order = services.place_staff_order(data, request.user)
    except services.OrderError as e:
        return JsonResponse({'error': e.code}, status=400)
    order = Order.objects.prefetch_related('items__menu_item', 'events').get(pk=order.pk)
    return JsonResponse({'order': for_staff(order, request.user)}, status=201)
