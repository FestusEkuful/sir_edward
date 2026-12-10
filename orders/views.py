"""The tracking page, and the JSON API the menu and tracking pages' scripts call.

POST /api/orders/              place an order            -> 201 {number, token}  | 400 {error}
GET  /api/orders/<token>/      an order, for its customer -> 200 {...}           | 404
POST /api/orders/find/         {number, phone}            -> 200 {token}         | 404

POSTs need Django's CSRF token in an X-CSRFToken header: the pages that call them set its cookie.
"""
import json

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from . import services
from .models import Order


def _json_body(request):
    try:
        return json.loads(request.body)
    except ValueError:
        return None


@ensure_csrf_cookie
def track(request):
    return render(request, 'track.html')


@require_POST
def place(request):
    try:
        order = services.place_order(_json_body(request))
    except services.OrderError as e:
        return JsonResponse({'error': e.code}, status=400)
    return JsonResponse({'number': order.number, 'token': str(order.token)}, status=201)


@never_cache  # an order changes: browsers must always ask again
@require_GET
def detail(request, token):
    order = Order.objects.filter(token=token).prefetch_related('items', 'events').first()
    if order is None:
        return JsonResponse({'error': 'not_found'}, status=404)
    return JsonResponse(services.for_customer(order))


@never_cache
@require_POST
def find(request):
    data = _json_body(request)
    if not isinstance(data, dict):
        return JsonResponse({'error': 'bad_request'}, status=400)
    number = services.digits(str(data.get('number', '')))
    order = services.find_order(int(number) if number else None, data.get('phone') if isinstance(data.get('phone'), str) else '')
    if order is None:
        return JsonResponse({'error': 'not_found'}, status=404)
    return JsonResponse({'token': str(order.token)})
