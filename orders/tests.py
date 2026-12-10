"""Tests for orders: run them with `uv run python manage.py test`."""
import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from menu.models import Category, MenuItem

from . import services
from .models import Order, OrderEvent, ShopSettings
from .services import OrderError


class OrdersTestCase(TestCase):
    def setUp(self):
        mains = Category.objects.create(name='Mains', section=Category.FOOD)
        wine = Category.objects.create(name='Wine', section=Category.DRINKS, online_ordering=False)
        self.steak = MenuItem.objects.create(name='Steak', category=mains, price=Decimal('24.90'))
        self.soup = MenuItem.objects.create(name='Soup', category=mains, price=Decimal('6.50'))
        self.red = MenuItem.objects.create(name='House Red', category=wine, price=Decimal('7.50'))
        ShopSettings.objects.update_or_create(pk=1, defaults={'delivery_fee': Decimal('3.50')})

    def order_data(self, **changes):
        data = {'items': [{'id': 'steak', 'qty': 2}], 'how': 'collection', 'name': 'Ama', 'phone': '024 123 4567',
                'address': '', 'lat': None, 'lng': None, 'acc': None, 'time': None, 'notes': ''}
        data.update(changes)
        return data

    def assertRefused(self, code, **changes):
        with self.assertRaises(OrderError) as e:
            services.place_order(self.order_data(**changes))
        self.assertEqual(e.exception.code, code)


class PlaceOrderTests(OrdersTestCase):
    def test_prices_come_from_the_menu(self):
        order = services.place_order(self.order_data(items=[{'id': 'steak', 'qty': 2, 'price': '0.01'}]))
        self.assertEqual(order.subtotal, Decimal('49.80'))
        self.assertEqual(order.total, Decimal('49.80'))
        line = order.items.get()
        self.assertEqual((line.name, line.unit_price, line.qty), ('Steak', Decimal('24.90'), 2))

    def test_order_numbers_start_at_1001(self):
        # exactly 1001 on a fresh database; Postgres doesn't wind its counter back when a test's
        # changes are undone, so here, after other tests, it may be further on
        self.assertGreaterEqual(services.place_order(self.order_data()).number, 1001)

    def test_delivery_adds_the_fee_from_shop_settings(self):
        ShopSettings.objects.filter(pk=1).update(delivery_fee=Decimal('5.00'))
        order = services.place_order(self.order_data(how='delivery', address='1 High St'))
        self.assertEqual((order.delivery_fee, order.total), (Decimal('5.00'), Decimal('54.80')))

    def test_collection_drops_the_address_and_location(self):
        order = services.place_order(self.order_data(address='1 High St', lat=5.6, lng=-0.2, acc=10))
        self.assertEqual((order.address, order.lat, order.delivery_fee), ('', None, Decimal('0')))

    def test_the_same_item_twice_is_added_together(self):
        order = services.place_order(self.order_data(items=[{'id': 'steak', 'qty': 1}, {'id': 'soup', 'qty': 1}, {'id': 'steak', 'qty': 2}]))
        self.assertEqual([(i.name, i.qty) for i in order.items.all()], [('Steak', 3), ('Soup', 1)])

    def test_placing_logs_the_first_stage(self):
        order = services.place_order(self.order_data())
        self.assertEqual(list(order.events.values_list('status', 'by')), [('new', None)])

    def test_wanted_time(self):
        self.assertEqual(services.place_order(self.order_data(time='19:30')).wanted_time.strftime('%H:%M'), '19:30')
        self.assertIsNone(services.place_order(self.order_data(time='7pm', phone='020 111 2222')).wanted_time)

    def test_an_exact_location_can_replace_the_address(self):
        order = services.place_order(self.order_data(how='delivery', lat=5.6, lng=-0.2, acc=30))
        self.assertEqual(order.location_accuracy, 30)
        self.assertRefused('missing_address', how='delivery', lat=5.6, lng=-0.2, acc=400)

    def test_refusals(self):
        self.assertRefused('bad_request', how='drone')
        self.assertRefused('missing_name', name='  ')
        self.assertRefused('missing_phone', phone='12')
        self.assertRefused('missing_address', how='delivery')
        self.assertRefused('too_long', notes='x' * 501)
        self.assertRefused('no_items', items=[])
        self.assertRefused('no_items', items=[{'id': 'steak', 'qty': 'lots'}])
        self.assertRefused('unknown_item', items=[{'id': 'lobster', 'qty': 1}])
        self.assertRefused('unknown_item', items=[{'id': 'house-red', 'qty': 1}])  # restaurant only
        self.assertRefused('bad_quantity', items=[{'id': 'steak', 'qty': 25}])
        with self.assertRaises(OrderError):
            services.place_order(['not', 'an', 'order'])

    def test_sold_out_and_removed_items_cannot_be_ordered(self):
        MenuItem.objects.filter(pk=self.steak.pk).update(available=False)
        self.assertRefused('unknown_item')
        MenuItem.objects.filter(pk=self.steak.pk).update(available=True, on_menu=False)
        self.assertRefused('unknown_item')

    def test_a_phone_can_place_three_orders_in_ten_minutes(self):
        for _ in range(3):
            services.place_order(self.order_data())
        self.assertRefused('too_many_orders')
        Order.objects.update(created_at=timezone.now() - timedelta(minutes=11))
        services.place_order(self.order_data())  # later on it's fine again

    def test_a_refused_order_saves_nothing(self):
        self.assertRefused('unknown_item', items=[{'id': 'steak', 'qty': 1}, {'id': 'lobster', 'qty': 1}])
        self.assertFalse(Order.objects.exists())


class FindAndStatusTests(OrdersTestCase):
    def test_find_matches_the_last_nine_digits_of_the_phone(self):
        order = services.place_order(self.order_data())
        self.assertEqual(services.find_order(order.number, '+233 24 123 4567'), order)
        self.assertIsNone(services.find_order(order.number, '024 999 9999'))
        self.assertIsNone(services.find_order(order.number + 1, '0241234567'))

    def test_find_only_looks_back_seven_days(self):
        order = services.place_order(self.order_data())
        Order.objects.update(created_at=timezone.now() - timedelta(days=8))
        self.assertIsNone(services.find_order(order.number, '0241234567'))

    def test_set_status_logs_who_did_it(self):
        user = User.objects.create_user('kofi', first_name='Kofi')
        order = services.place_order(self.order_data())
        services.set_status(order, 'confirmed', user)
        services.set_status(order, 'confirmed', user)  # again: nothing new
        self.assertEqual(list(order.events.values_list('status', 'by_name')), [('new', ''), ('confirmed', 'Kofi')])

    def test_collection_orders_cannot_go_out_for_delivery(self):
        order = services.place_order(self.order_data())
        with self.assertRaises(OrderError):
            services.set_status(order, 'out_for_delivery')
        with self.assertRaises(OrderError):
            services.set_status(order, 'eaten')


class ApiTests(OrdersTestCase):
    def setUp(self):
        super().setUp()
        self.browser = Client(enforce_csrf_checks=True)  # like a real browser: POSTs need the token

    def post(self, url, data, csrf=True):
        headers = {}
        if csrf:
            self.browser.get(reverse('menu'))  # the menu page sets the CSRF cookie
            headers['HTTP_X_CSRFTOKEN'] = self.browser.cookies['csrftoken'].value
        return self.browser.post(url, json.dumps(data), content_type='application/json', **headers)

    def test_placing_an_order(self):
        res = self.post(reverse('order-place'), self.order_data())
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['number'], Order.objects.get().number)

    def test_a_refused_order_says_why(self):
        res = self.post(reverse('order-place'), self.order_data(name=''))
        self.assertEqual((res.status_code, res.json()), (400, {'error': 'missing_name'}))
        res = self.browser.post(reverse('order-place'), 'not json', content_type='application/json',
                                HTTP_X_CSRFTOKEN=self.browser.cookies['csrftoken'].value)
        self.assertEqual(res.json(), {'error': 'bad_request'})

    def test_posts_without_the_csrf_token_are_refused(self):
        self.assertEqual(self.post(reverse('order-place'), self.order_data(), csrf=False).status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_tracking_shows_the_order_but_not_the_phone_or_location(self):
        order = services.place_order(self.order_data(how='delivery', address='1 High St', lat=5.6, lng=-0.2, acc=30))
        data = self.browser.get(reverse('order-detail', args=[order.token])).json()
        self.assertEqual((data['number'], data['status'], data['total']), (order.number, 'new', '53.30'))
        self.assertEqual(data['items'], [{'name': 'Steak', 'qty': 2, 'price': '24.90'}])
        self.assertTrue(data['has_location'])
        text = json.dumps(data)
        for private in ('024', '5.6', 'phone', 'lat'):
            self.assertNotIn(private, text)

    def test_an_unknown_tracking_link_is_404(self):
        res = self.browser.get('/api/orders/12345678-1234-1234-1234-123456789012/')
        self.assertEqual(res.status_code, 404)

    def test_find(self):
        order = services.place_order(self.order_data())
        res = self.post(reverse('order-find'), {'number': order.number, 'phone': '0241234567'})
        self.assertEqual(res.json(), {'token': str(order.token)})
        self.assertEqual(self.post(reverse('order-find'), {'number': order.number, 'phone': '0200000000'}).status_code, 404)
        self.assertEqual(self.post(reverse('order-find'), {'number': 'abc', 'phone': 'x'}).status_code, 404)

    def test_pages_carry_the_delivery_fee_and_the_csrf_cookie(self):
        ShopSettings.objects.filter(pk=1).update(delivery_fee=Decimal('4.25'))
        res = self.browser.get(reverse('menu'))
        self.assertContains(res, 'data-delivery-fee="4.25"')
        self.assertIn('csrftoken', res.cookies)
        self.assertIn('csrftoken', self.browser.get(reverse('track')).cookies)


class AdminTests(OrdersTestCase):
    def setUp(self):
        super().setUp()
        self.manager = User.objects.create_superuser('manager', '', 'pw', first_name='Efua')
        self.client.force_login(self.manager)

    def test_pages_load(self):
        order = services.place_order(self.order_data())
        for url in (reverse('admin:orders_order_changelist'), reverse('admin:orders_order_change', args=[order.pk]),
                    reverse('admin:orders_order_changelist') + f'?q=%23{order.number}'):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertRedirects(self.client.get(reverse('admin:orders_shopsettings_changelist')),
                             reverse('admin:orders_shopsettings_change', args=[1]))

    def test_actions_move_orders_and_log_who(self):
        collect = services.place_order(self.order_data())
        deliver = services.place_order(self.order_data(how='delivery', address='1 High St'))
        url = reverse('admin:orders_order_changelist')
        self.client.post(url, {'action': 'move_to_out_for_delivery', '_selected_action': [collect.pk, deliver.pk]})
        collect.refresh_from_db(); deliver.refresh_from_db()
        self.assertEqual((collect.status, deliver.status), ('new', 'out_for_delivery'))
        self.assertEqual(OrderEvent.objects.filter(order=deliver).last().by_name, 'Efua')
