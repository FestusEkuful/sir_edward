"""The staff board (/staff/), its sign-in page, and the JSON API the board's script calls.

GET  /staff/api/orders/?since=<ISO time>   orders in progress, plus those finished since then
POST /staff/api/orders/<id>/status/        {status} -> the order as it is now | 403 not_allowed

Each order says which stages the signed-in person may move it to ("moves"), from staff/roles.py;
moving one checks that again on the server.
"""
import functools
import json
from datetime import datetime, time

from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from orders import services
from orders.models import Order

from .roles import ROLES, allowed_moves, is_staff_member, roles_of

FINISHED = [Order.Status.COMPLETED, Order.Status.CANCELLED]


class StaffLoginView(auth_views.LoginView):
    template_name = 'staff/login.html'
    redirect_authenticated_user = True


def _name(user):
    return user.get_full_name() or user.get_username()


@login_required
def board(request):
    if not is_staff_member(request.user):
        # signed in, but with no role: say so instead of showing an empty board
        return render(request, 'staff/login.html', {'not_staff': True}, status=403)
    roles = sorted(roles_of(request.user), key=ROLES.index)
    return render(request, 'staff.html', {'staff_name': _name(request.user), 'roles': roles})


def staff_api(view):
    """For the board's API: JSON errors rather than a redirect to the sign-in page."""
    @functools.wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({'error': 'signed_out'}, status=401)
        if not is_staff_member(request.user):
            return JsonResponse({'error': 'not_staff'}, status=403)
        return view(request, *args, **kwargs)
    return wrapper


def for_staff(order, user):
    return {
        'id': order.id,
        'status': order.status,
        'fulfilment': order.fulfilment,
        'created_at': order.created_at.isoformat(),
        'updated_at': order.updated_at.isoformat(),
        'customer_name': order.customer_name,
        'phone': order.phone,
        'address': order.address,
        'lat': order.lat,
        'lng': order.lng,
        'location_accuracy': order.location_accuracy,
        'wanted_time': order.wanted_time.strftime('%H:%M') if order.wanted_time else None,
        'notes': order.notes,
        'subtotal': str(order.subtotal),
        'delivery_fee': str(order.delivery_fee),
        'total': str(order.total),
        'items': [{'name': i.name, 'qty': i.qty, 'price': str(i.unit_price)} for i in order.items.all()],
        'events': [{'status': e.status, 'at': e.at.isoformat(), 'by': e.by_name or None} for e in order.events.all()],
        'moves': allowed_moves(user, order),
    }


def _since(request):
    """The board shows orders finished since the start of the tablet's day; it sends that time."""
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
             .prefetch_related('items', 'events').order_by('id'))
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
    order = Order.objects.prefetch_related('items', 'events').get(pk=pk)
    return JsonResponse({'order': for_staff(order, request.user)})
