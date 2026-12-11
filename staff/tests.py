"""Tests for the staff board, roles and staff accounts: run them with `uv run python manage.py test`."""
import json
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from orders.models import Order, OrderEvent

from .roles import DRIVER, FRONT_OF_HOUSE, KITCHEN, MANAGER, ROLES, allowed_moves

S = Order.Status


def make_order(status=S.NEW, fulfilment=Order.Fulfilment.DELIVERY):
    return Order.objects.create(status=status, fulfilment=fulfilment, customer_name='Ama', phone='024 123 4567',
                                subtotal=Decimal('10'), delivery_fee=Decimal('3.50'), total=Decimal('13.50'))


class StaffTestCase(TestCase):
    def person(self, username, *roles, **fields):
        user = User.objects.create_user(username, password='pass-1234', **fields)
        user.groups.add(*Group.objects.filter(name__in=roles))
        return user

    def signed_in(self, user, **kwargs):
        client = Client(**kwargs)
        client.force_login(user)
        return client


class RoleTests(StaffTestCase):
    """Which moves each role may make (staff/roles.py)."""

    def moves(self, user, status, fulfilment=Order.Fulfilment.DELIVERY):
        return set(allowed_moves(User.objects.get(pk=user.pk), make_order(status, fulfilment)))

    def test_migrate_creates_the_roles(self):
        self.assertEqual(set(Group.objects.values_list('name', flat=True)), set(ROLES))
        manager = Group.objects.get(name=MANAGER)
        codes = set(manager.permissions.values_list('codename', flat=True))
        self.assertTrue({'change_menuitem', 'add_menuitem', 'change_shopsettings', 'add_user'} <= codes)
        self.assertNotIn('delete_order', codes)  # orders are a record: nobody but the owner deletes them
        for role in (FRONT_OF_HOUSE, KITCHEN, DRIVER):
            self.assertFalse(Group.objects.get(name=role).permissions.exists())

    def test_front_of_house(self):
        foh = self.person('foh', FRONT_OF_HOUSE)
        self.assertEqual(self.moves(foh, S.NEW), {S.CONFIRMED, S.CANCELLED})
        self.assertEqual(self.moves(foh, S.CONFIRMED), {S.NEW, S.CANCELLED})  # undo a confirm
        self.assertEqual(self.moves(foh, S.PREPARING), set())
        self.assertEqual(self.moves(foh, S.READY, Order.Fulfilment.COLLECTION), {S.COMPLETED})
        self.assertEqual(self.moves(foh, S.READY), set())  # delivery orders go out with a driver
        self.assertEqual(self.moves(foh, S.CANCELLED), {S.NEW})  # restore a cancelled order

    def test_kitchen(self):
        cook = self.person('cook', KITCHEN)
        self.assertEqual(self.moves(cook, S.NEW), set())
        self.assertEqual(self.moves(cook, S.CONFIRMED), {S.PREPARING})
        self.assertEqual(self.moves(cook, S.PREPARING), {S.READY, S.CONFIRMED})
        self.assertEqual(self.moves(cook, S.READY), {S.PREPARING})
        self.assertEqual(self.moves(cook, S.CANCELLED), set())

    def test_driver(self):
        driver = self.person('driver', DRIVER)
        self.assertEqual(self.moves(driver, S.PREPARING), set())
        self.assertEqual(self.moves(driver, S.READY), {S.OUT_FOR_DELIVERY})
        self.assertEqual(self.moves(driver, S.OUT_FOR_DELIVERY), {S.COMPLETED, S.READY})
        self.assertEqual(self.moves(driver, S.READY, Order.Fulfilment.COLLECTION), set())

    def test_roles_add_up(self):
        both = self.person('both', FRONT_OF_HOUSE, KITCHEN)
        self.assertEqual(self.moves(both, S.CONFIRMED), {S.PREPARING, S.NEW, S.CANCELLED})

    def test_manager_and_owner_can_make_any_step(self):
        boss = self.person('boss', MANAGER)
        owner = User.objects.create_superuser('owner', password='pass-1234')
        for user in (boss, owner):
            self.assertEqual(self.moves(user, S.PREPARING), {S.READY, S.CONFIRMED, S.CANCELLED})
            self.assertEqual(self.moves(user, S.COMPLETED), {S.OUT_FOR_DELIVERY, S.CANCELLED})

    def test_no_role_no_moves(self):
        self.assertEqual(self.moves(self.person('nobody'), S.NEW), set())


class SignInTests(StaffTestCase):
    def test_board_needs_signing_in(self):
        response = Client().get(reverse('staff-board'))
        self.assertRedirects(response, reverse('staff-login') + '?next=' + reverse('staff-board'))

    def test_sign_in_and_out(self):
        self.person('ama', FRONT_OF_HOUSE, first_name='Ama')
        client = Client()
        self.assertEqual(client.get(reverse('staff-login')).status_code, 200)
        response = client.post(reverse('staff-login'), {'username': 'ama', 'password': 'pass-1234'})
        self.assertRedirects(response, reverse('staff-board'), fetch_redirect_response=False)
        # /staff/ sends front of house to their orders board
        self.assertRedirects(client.get(reverse('staff-board')), reverse('staff-orders-board'))
        board = client.get(reverse('staff-orders-board'))
        self.assertContains(board, 'Ama')
        self.assertContains(board, 'data-orders-url')
        response = client.post(reverse('staff-logout'))
        self.assertRedirects(response, reverse('staff-login'))
        self.assertEqual(client.get(reverse('staff-board')).status_code, 302)

    def test_wrong_password(self):
        self.person('ama', FRONT_OF_HOUSE)
        response = Client().post(reverse('staff-login'), {'username': 'ama', 'password': 'nope'})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "don't match")

    def test_inactive_people_cannot_sign_in(self):
        self.person('gone', FRONT_OF_HOUSE, is_active=False)
        response = Client().post(reverse('staff-login'), {'username': 'gone', 'password': 'pass-1234'})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn('_auth_user_id', response.client.session)

    def test_account_with_no_role(self):
        response = self.signed_in(self.person('nobody')).get(reverse('staff-board'))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, 'no staff role', status_code=403)


class BoardApiTests(StaffTestCase):
    def setUp(self):
        self.foh = self.person('foh', FRONT_OF_HOUSE, first_name='Kofi')
        self.cook = self.person('cook', KITCHEN)

    def move(self, user, order, status, client=None):
        client = client or self.signed_in(user)
        return client.post(reverse('staff-move', args=[order.pk]), json.dumps({'status': status}),
                           content_type='application/json')

    def test_api_answers_in_json_when_signed_out_or_not_staff(self):
        order = make_order()
        for client, code, error in ((Client(), 401, 'signed_out'), (self.signed_in(self.person('nobody')), 403, 'not_staff')):
            response = client.get(reverse('staff-orders'))
            self.assertEqual((response.status_code, response.json()), (code, {'error': error}))
            response = self.move(None, order, S.CONFIRMED, client)
            self.assertEqual(response.status_code, code)
        order.refresh_from_db()
        self.assertEqual(order.status, S.NEW)

    def test_orders_list(self):
        new = make_order()
        done_today = make_order(S.COMPLETED)
        done_before = make_order(S.COMPLETED)
        Order.objects.filter(pk=done_before.pk).update(updated_at=timezone.now() - timedelta(days=2))
        since = (timezone.now() - timedelta(hours=1)).isoformat()
        response = self.signed_in(self.cook).get(reverse('staff-orders'), {'since': since})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Cache-Control'], 'max-age=0, no-cache, no-store, must-revalidate, private')
        orders = {o['id']: o for o in response.json()['orders']}
        self.assertEqual(set(orders), {new.pk, done_today.pk})
        self.assertEqual(orders[new.pk]['moves'], [])  # the kitchen waits for front of house
        self.assertEqual(orders[new.pk]['total'], '13.50')

    def test_front_of_house_confirms(self):
        order = make_order()
        response = self.move(self.foh, order, S.CONFIRMED)
        self.assertEqual(response.status_code, 200)
        data = response.json()['order']
        self.assertEqual(data['status'], S.CONFIRMED)
        self.assertEqual(data['events'][-1]['by'], 'Kofi')
        event = OrderEvent.objects.get(order=order)
        self.assertEqual((event.status, event.by), (S.CONFIRMED, self.foh))

    def test_kitchen_cannot_confirm(self):
        order = make_order()
        response = self.move(self.cook, order, S.CONFIRMED)
        self.assertEqual((response.status_code, response.json()), (403, {'error': 'not_allowed'}))
        order.refresh_from_db()
        self.assertEqual(order.status, S.NEW)
        self.assertFalse(OrderEvent.objects.exists())

    def test_cannot_skip_steps(self):
        order = make_order()
        response = self.move(self.person('boss', MANAGER), order, S.READY)
        self.assertEqual(response.status_code, 403)

    def test_stale_tap_does_not_undo_someone_elses_move(self):
        order = make_order(S.PREPARING)
        boss = self.person('boss', MANAGER)
        # the kitchen marks it ready while a manager's tablet still shows "preparing"
        self.assertEqual(self.move(self.cook, order, S.READY).status_code, 200)
        # a second tablet still shows it as preparing; "back to confirmed" from there is refused, not applied
        response = self.move(self.cook, order, S.CONFIRMED)
        self.assertEqual(response.json(), {'error': 'not_allowed'})
        order.refresh_from_db()
        self.assertEqual(order.status, S.READY)
        self.assertEqual(self.move(boss, order, S.READY).status_code, 200)  # already there: no change, no error
        self.assertEqual(OrderEvent.objects.filter(order=order).count(), 1)

    def test_bad_requests(self):
        order = make_order()
        client = self.signed_in(self.foh)
        bad_json = client.post(reverse('staff-move', args=[order.pk]), 'not json', content_type='application/json')
        self.assertEqual(bad_json.status_code, 400)
        self.assertEqual(self.move(self.foh, order, 'eaten').json(), {'error': 'bad_status'})
        missing = client.post(reverse('staff-move', args=[999999]), json.dumps({'status': S.CONFIRMED}),
                              content_type='application/json')
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(client.get(reverse('staff-move', args=[order.pk])).status_code, 405)

    def test_moves_need_the_csrf_token(self):
        order = make_order()
        client = self.signed_in(self.foh, enforce_csrf_checks=True)
        self.assertEqual(self.move(self.foh, order, S.CONFIRMED, client).status_code, 403)
        order.refresh_from_db()
        self.assertEqual(order.status, S.NEW)


class StaffAccountAdminTests(StaffTestCase):
    def setUp(self):
        self.boss = self.person('boss', MANAGER, is_staff=True)
        self.owner = User.objects.create_superuser('owner', password='pass-1234')

    def test_managers_do_not_see_superusers_or_the_superuser_box(self):
        client = self.signed_in(self.boss)
        listing = client.get(reverse('admin:auth_user_changelist'))
        self.assertContains(listing, 'boss')
        self.assertNotContains(listing, 'owner')
        self.assertEqual(client.get(reverse('admin:auth_user_change', args=[self.owner.pk])).status_code, 302)
        page = client.get(reverse('admin:auth_user_change', args=[self.boss.pk]))
        self.assertNotContains(page, 'is_superuser')
        self.assertNotContains(page, 'user_permissions')

    def test_manager_cannot_make_themselves_superuser(self):
        client = self.signed_in(self.boss)
        client.post(reverse('admin:auth_user_change', args=[self.boss.pk]), {
            'username': 'boss', 'is_active': 'on', 'is_superuser': 'on',
            'groups': [Group.objects.get(name=MANAGER).pk]})
        self.boss.refresh_from_db()
        self.assertFalse(self.boss.is_superuser)

    def test_ticking_manager_gives_admin_access(self):
        cook = self.person('cook', KITCHEN)
        self.assertFalse(cook.is_staff)
        client = self.signed_in(self.boss)
        manager, kitchen = Group.objects.get(name=MANAGER), Group.objects.get(name=KITCHEN)
        url = reverse('admin:auth_user_change', args=[cook.pk])
        response = client.post(url, {'username': 'cook', 'is_active': 'on', 'groups': [kitchen.pk, manager.pk]})
        self.assertEqual(response.status_code, 302)
        cook.refresh_from_db()
        self.assertTrue(cook.is_staff)
        client.post(url, {'username': 'cook', 'is_active': 'on', 'groups': [kitchen.pk]})
        cook.refresh_from_db()
        self.assertFalse(cook.is_staff)

    def test_kitchen_staff_cannot_open_the_admin(self):
        client = self.signed_in(self.person('cook', KITCHEN))
        self.assertEqual(client.get(reverse('admin:index')).status_code, 302)


class WrongPasswordTests(StaffTestCase):
    """django-axes: 5 wrong passwords lock that username, from that address, for 15 minutes."""

    def setUp(self):
        self.person('ama', FRONT_OF_HOUSE)

    def sign_in(self, password, ip='203.0.113.5', url='staff-login', username='ama'):
        return Client(REMOTE_ADDR=ip).post(reverse(url), {'username': username, 'password': password})

    def test_locked_after_five_wrong_passwords(self):
        for _ in range(4):
            self.assertEqual(self.sign_in('nope').status_code, 200)  # the form again, with the error
        locked = self.sign_in('nope')
        self.assertEqual(locked.status_code, 429)
        self.assertContains(locked, 'Too many tries', status_code=429)
        self.assertContains(locked, '15 minutes', status_code=429)
        # now even the right password is refused, from there
        self.assertEqual(self.sign_in('pass-1234').status_code, 429)
        # but not from somewhere else: a stranger's wrong guesses don't lock the staff out
        self.assertRedirects(self.sign_in('pass-1234', ip='198.51.100.7'), reverse('staff-board'), fetch_redirect_response=False)

    def test_admin_sign_in_counts_too(self):
        User.objects.create_superuser('owner', password='pass-1234')
        for _ in range(5):
            response = self.sign_in('nope', url='admin:login', username='owner')
        self.assertEqual(response.status_code, 429)

    def test_signing_in_clears_earlier_mistakes(self):
        for _ in range(4):
            self.sign_in('nope')
        self.assertEqual(self.sign_in('pass-1234').status_code, 302)
        for _ in range(4):
            self.assertEqual(self.sign_in('nope').status_code, 200)

    def test_managers_can_unlock_people(self):
        for _ in range(5):
            self.sign_in('nope')
        boss = self.person('boss', MANAGER, is_staff=True)
        client = self.signed_in(boss)
        listing = client.get(reverse('admin:axes_accessattempt_changelist'))
        self.assertContains(listing, 'ama')
        from axes.models import AccessAttempt
        attempt = AccessAttempt.objects.get(username='ama')
        client.post(reverse('admin:axes_accessattempt_delete', args=[attempt.pk]), {'post': 'yes'})
        self.assertRedirects(self.sign_in('pass-1234'), reverse('staff-board'), fetch_redirect_response=False)


class ScreenTests(StaffTestCase):
    """Who lands where, and who may open what (PAGES in staff/roles.py)."""

    def test_each_role_lands_on_its_own_screen(self):
        owner = User.objects.create_superuser('owner', password='pass-1234')
        for user, page in ((self.person('foh', FRONT_OF_HOUSE), 'staff-orders-board'),
                           (self.person('cook', KITCHEN), 'staff-kitchen'),
                           (self.person('driver', DRIVER), 'staff-deliveries'),
                           (self.person('boss', MANAGER), 'staff-dashboard'),
                           (owner, 'staff-dashboard')):
            response = self.signed_in(user).get(reverse('staff-board'))
            self.assertRedirects(response, reverse(page), fetch_redirect_response=False)

    def test_screens_check_the_role_on_the_server(self):
        allowed = {
            FRONT_OF_HOUSE: {'staff-orders-board', 'staff-new-order'},
            KITCHEN: {'staff-kitchen'},
            DRIVER: {'staff-deliveries'},
            MANAGER: {'staff-dashboard', 'staff-orders-board', 'staff-new-order', 'staff-kitchen',
                      'staff-deliveries', 'staff-history', 'staff-history-csv'},
        }
        every = allowed[MANAGER]
        for role, mine in allowed.items():
            client = self.signed_in(self.person(role.lower().replace(' ', '-'), role))
            for page in every:
                response = client.get(reverse(page))
                self.assertEqual(response.status_code, 200 if page in mine else 403, f'{role} opening {page}')
                if page not in mine and not page.endswith('csv'):
                    self.assertContains(response, 'Not for your role', status_code=403)

    def test_sidebar_lists_only_your_screens(self):
        page = self.signed_in(self.person('cook', KITCHEN)).get(reverse('staff-kitchen'))
        self.assertContains(page, f'href="{reverse("staff-kitchen")}"')
        self.assertNotContains(page, f'href="{reverse("staff-new-order")}"')
        self.assertNotContains(page, reverse('admin:menu_menuitem_changelist'))  # no admin links either
        boss = self.person('boss', MANAGER, is_staff=True)
        page = self.signed_in(boss).get(reverse('staff-dashboard'))
        self.assertContains(page, f'href="{reverse("staff-history")}"')
        self.assertContains(page, reverse('admin:menu_menuitem_changelist'))

    def test_screens_need_signing_in(self):
        for page in ('staff-dashboard', 'staff-kitchen', 'staff-history-csv'):
            response = Client().get(reverse(page))
            self.assertRedirects(response, reverse('staff-login') + '?next=' + reverse(page))

    def test_no_template_comment_leaks_onto_a_page(self):
        # Django's {# #} only works on one line: a longer one is printed as page text
        client = self.signed_in(User.objects.create_superuser('owner', password='pass-1234'))
        for page in ('staff-dashboard', 'staff-orders-board', 'staff-new-order', 'staff-kitchen',
                     'staff-deliveries', 'staff-history'):
            response = client.get(reverse(page))
            self.assertNotContains(response, '{#')
            self.assertNotContains(response, '#}')
        self.assertNotContains(Client().get(reverse('staff-login')), '{#')

    def test_board_shows_its_own_stages(self):
        page = self.signed_in(self.person('cook', KITCHEN)).get(reverse('staff-kitchen'))
        self.assertContains(page, 'data-view="kitchen"')
        self.assertContains(page, 'data-tab="preparing"')
        self.assertNotContains(page, 'data-tab="new"')


class ContactDetailsTests(StaffTestCase):
    """Customers' phone numbers and addresses go only to those who need them."""

    def contact(self, user):
        delivery = make_order(S.READY)
        Order.objects.filter(pk=delivery.pk).update(address='12 Ring Road')
        collection = make_order(S.READY, Order.Fulfilment.COLLECTION)
        orders = {o['id']: o for o in self.signed_in(user).get(reverse('staff-orders')).json()['orders']}
        return ((orders[delivery.pk]['phone'], orders[delivery.pk]['address']),
                (orders[collection.pk]['phone'], orders[collection.pk]['address']))

    def test_front_of_house_and_managers_see_them(self):
        for role in (FRONT_OF_HOUSE, MANAGER):
            delivery, collection = self.contact(self.person(role, role))
            self.assertEqual(delivery, ('024 123 4567', '12 Ring Road'))
            self.assertEqual(collection[0], '024 123 4567')

    def test_drivers_see_them_for_deliveries_only(self):
        delivery, collection = self.contact(self.person('driver', DRIVER))
        self.assertEqual(delivery, ('024 123 4567', '12 Ring Road'))
        self.assertEqual(collection, (None, None))

    def test_the_kitchen_does_not(self):
        delivery, collection = self.contact(self.person('cook', KITCHEN))
        self.assertEqual((delivery, collection), ((None, None), (None, None)))


class StaffOrderTests(StaffTestCase):
    """New order: front of house takes phone and walk-in orders (orders/services.py place_staff_order)."""

    def setUp(self):
        from menu.models import Category, MenuItem
        food = Category.objects.create(name='Mains')
        bar = Category.objects.create(name='Bar', section=Category.DRINKS, online_ordering=False)
        MenuItem.objects.create(category=food, name='Jollof', slug='jollof', price=Decimal('10.00'))
        MenuItem.objects.create(category=food, name='Banku', slug='banku', price=Decimal('8.00'), available=False)
        MenuItem.objects.create(category=bar, name='Palm wine', slug='palm-wine', price=Decimal('5.00'))
        self.foh = self.person('foh', FRONT_OF_HOUSE, first_name='Kofi')

    def place(self, data, user=None, client=None):
        client = client or self.signed_in(user or self.foh)
        body = {'channel': 'walk_in', 'how': 'collection', 'items': [{'id': 'jollof', 'qty': 2}], **data}
        return client.post(reverse('staff-place'), json.dumps(body), content_type='application/json')

    def test_walk_in_needs_no_name_or_phone_and_goes_straight_to_the_kitchen(self):
        response = self.place({'items': [{'id': 'jollof', 'qty': 2, 'price': '0.01'}]})
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get(pk=response.json()['order']['id'])
        self.assertEqual((order.status, order.channel, order.customer_name, order.phone),
                         (S.CONFIRMED, Order.Channel.WALK_IN, 'Walk-in', ''))
        self.assertEqual(order.total, Decimal('20.00'))  # the menu's price, not the one sent
        events = list(order.events.values_list('status', 'by_name'))
        self.assertEqual(events, [(S.NEW, 'Kofi'), (S.CONFIRMED, 'Kofi')])

    def test_phone_orders_need_a_name_and_a_number(self):
        self.assertEqual(self.place({'channel': 'phone'}).json(), {'error': 'missing_name'})
        self.assertEqual(self.place({'channel': 'phone', 'name': 'Ama', 'phone': '12'}).json(), {'error': 'missing_phone'})
        response = self.place({'channel': 'phone', 'name': 'Ama', 'phone': '024 123 4567'})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Order.objects.get().channel, Order.Channel.PHONE)

    def test_phone_delivery_needs_an_address_and_adds_the_fee(self):
        data = {'channel': 'phone', 'how': 'delivery', 'name': 'Ama', 'phone': '024 123 4567'}
        self.assertEqual(self.place(data).json(), {'error': 'missing_address'})
        response = self.place({**data, 'address': '12 Ring Road', 'time': '19:30'})
        self.assertEqual(response.status_code, 201)
        order = Order.objects.get()
        self.assertEqual((order.delivery_fee, order.total, order.wanted_time.hour), (Decimal('3.50'), Decimal('23.50'), 19))

    def test_walk_ins_are_not_delivered(self):
        self.assertEqual(self.place({'how': 'delivery', 'address': 'x'}).json(), {'error': 'bad_request'})

    def test_restaurant_only_items_are_for_walk_ins(self):
        drink = {'items': [{'id': 'palm-wine', 'qty': 1}]}
        self.assertEqual(self.place(drink).status_code, 201)
        phone = {**drink, 'channel': 'phone', 'name': 'Ama', 'phone': '024 123 4567'}
        self.assertEqual(self.place(phone).json(), {'error': 'unknown_item'})

    def test_sold_out_items_cannot_be_ordered(self):
        self.assertEqual(self.place({'items': [{'id': 'banku', 'qty': 1}]}).json(), {'error': 'unknown_item'})

    def test_no_limit_on_orders_per_phone_number(self):
        data = {'channel': 'phone', 'name': 'Ama', 'phone': '024 123 4567'}
        for _ in range(5):
            self.assertEqual(self.place(data).status_code, 201)

    def test_only_front_of_house_and_managers_place_orders(self):
        response = self.place({}, user=self.person('cook', KITCHEN))
        self.assertEqual((response.status_code, response.json()), (403, {'error': 'not_allowed'}))
        self.assertEqual(self.place({}, user=self.person('boss', MANAGER)).status_code, 201)
        self.assertEqual(Order.objects.count(), 1)

    def test_needs_the_csrf_token(self):
        client = self.signed_in(self.foh, enforce_csrf_checks=True)
        self.assertEqual(self.place({}, client=client).status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_new_order_screen_lists_the_menu(self):
        page = self.signed_in(self.foh).get(reverse('staff-new-order'))
        self.assertContains(page, '"walk_in_only": true')  # the palm wine
        self.assertContains(page, 'Jollof')


class DashboardTests(StaffTestCase):
    """The manager's numbers (staff/stats.py), worked out at a fixed time: 2 p.m. today."""

    def setUp(self):
        from datetime import datetime, time
        self.now = timezone.make_aware(datetime.combine(timezone.localdate(), time(14)))

    def order(self, status, total, at, phone='024 123 4567', channel=Order.Channel.ONLINE):
        order = Order.objects.create(status=status, fulfilment=Order.Fulfilment.COLLECTION, channel=channel,
                                     customer_name='Ama', phone=phone, subtotal=total, delivery_fee=0, total=total)
        Order.objects.filter(pk=order.pk).update(created_at=at)
        return order

    def test_figures(self):
        from . import stats
        hour = timedelta(hours=1)
        self.order(S.COMPLETED, Decimal('13.50'), self.now - 2 * hour)
        self.order(S.COMPLETED, Decimal('20.00'), self.now - hour, phone='+233 24 123 4567', channel=Order.Channel.PHONE)
        self.order(S.CANCELLED, Decimal('50.00'), self.now - hour)
        self.order(S.NEW, Decimal('10.00'), self.now - hour, phone='020 000 0000')
        self.order(S.COMPLETED, Decimal('10.00'), self.now - timedelta(days=1) - hour)  # yesterday, earlier in the day
        self.order(S.COMPLETED, Decimal('99.00'), self.now - timedelta(days=1) + hour)  # yesterday, after this time

        data = stats.dashboard('today', now=self.now)
        f = data['figures']
        self.assertEqual(f['takings'], Decimal('33.50'))        # completed only
        self.assertEqual((f['orders'], f['completed'], f['cancelled']), (3, 2, 1))
        self.assertEqual(f['average'], Decimal('16.75'))
        self.assertEqual(f['customers'], 2)                     # the same number written two ways counts once
        self.assertEqual(data['deltas']['takings'], 235)        # 33.50 against yesterday's 10.00 by 2 p.m.
        self.assertEqual(data['live']['new'], 1)
        self.assertEqual(sum(b['takings'] for b in data['chart']['bars']), Decimal('33.50'))
        phone = next(row for row in data['channels']['channel'] if row['label'] == 'Phone')
        self.assertEqual((phone['n'], phone['pct']), (1, 33))

    def test_prep_time_runs_from_confirmed_to_ready(self):
        from . import stats
        order = self.order(S.READY, Decimal('10'), self.now - timedelta(hours=1))
        for status, minutes in ((S.CONFIRMED, 50), (S.READY, 38)):
            event = OrderEvent.objects.create(order=order, status=status)
            OrderEvent.objects.filter(pk=event.pk).update(at=self.now - timedelta(minutes=minutes))
        self.assertEqual(stats.dashboard('today', now=self.now)['figures']['prep_minutes'], 12)

    def test_page(self):
        make_order(S.COMPLETED)
        page = self.signed_in(self.person('boss', MANAGER)).get(reverse('staff-dashboard'), {'period': '7d'})
        self.assertContains(page, 'Total revenue')
        self.assertContains(page, '$13.50')
        self.assertContains(page, 'aria-current="page">7 days')


class HistoryTests(StaffTestCase):
    def setUp(self):
        self.client = self.signed_in(self.person('boss', MANAGER))

    def test_search_and_filters(self):
        ama = make_order(S.COMPLETED)
        Order.objects.create(status=S.NEW, fulfilment=Order.Fulfilment.COLLECTION, customer_name='Kwame',
                             phone='055 555 5555', subtotal=1, delivery_fee=0, total=1)
        found = lambda **q: [o.pk for o in self.client.get(reverse('staff-history'), q).context['page'].object_list]
        self.assertEqual(len(found()), 2)
        self.assertEqual(found(q='0241234567'), [ama.pk])       # typed without the spaces it was saved with
        self.assertEqual(found(q=f'#{ama.pk}'), [ama.pk])
        self.assertEqual(found(q='kwa', status='completed'), [])
        self.assertEqual(found(status='active'), [Order.objects.get(customer_name='Kwame').pk])

    def test_csv_export_cannot_carry_spreadsheet_formulas(self):
        order = make_order(S.COMPLETED)
        Order.objects.filter(pk=order.pk).update(customer_name='=HYPERLINK("http://bad.example")')
        response = self.client.get(reverse('staff-history-csv'))
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8')
        text = response.content.decode('utf-8-sig')
        self.assertIn(f'{order.pk},', text)
        self.assertIn("'=HYPERLINK", text)
        self.assertNotIn(',=HYPERLINK', text)
