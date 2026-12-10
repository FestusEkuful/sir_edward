"""Tests for the menu: run them with `uv run python manage.py test`."""
import shutil
import tempfile
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from .models import PHOTO_MAX_SIDE, Category, MenuItem

MEDIA = tempfile.mkdtemp()  # uploads made by the tests go here, not into media/


def png(width, height):
    out = BytesIO()
    Image.new('RGBA', (width, height), (200, 80, 20, 255)).save(out, 'PNG')
    return SimpleUploadedFile('big.png', out.getvalue(), content_type='image/png')


@override_settings(MEDIA_ROOT=MEDIA)
class MenuTestCase(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.mains = Category.objects.create(name='Mains', section=Category.FOOD)
        self.wine = Category.objects.create(name='Wine', section=Category.DRINKS, online_ordering=False, note='In the restaurant only')
        self.steak = MenuItem.objects.create(name='Steak', category=self.mains, price=Decimal('24.90'), featured=True)
        self.soup = MenuItem.objects.create(name='Soup', category=self.mains, price=Decimal('6.50'))
        self.red = MenuItem.objects.create(name='House Red', category=self.wine, price=Decimal('7.50'))


class PagesTests(MenuTestCase):
    def test_menu_lists_items_that_can_be_ordered(self):
        page = self.client.get(reverse('menu')).content.decode()
        self.assertIn('data-id="steak" data-name="Steak" data-price="24.90"', page)
        self.assertIn('$24.90', page)

    def test_a_new_price_shows_on_the_menu(self):
        self.steak.price = Decimal('26.00')
        self.steak.save()
        page = self.client.get(reverse('menu')).content.decode()
        self.assertIn('data-price="26.00"', page)
        self.assertNotIn('24.90', page)

    def test_sold_out_items_are_listed_but_cannot_be_ordered(self):
        self.soup.available = False
        self.soup.save()
        page = self.client.get(reverse('menu')).content.decode()
        self.assertIn('<h2>Soup</h2>', page)
        self.assertIn('Sold out today', page)
        self.assertNotIn('data-id="soup"', page)

    def test_items_off_the_menu_are_not_shown(self):
        self.soup.on_menu = False
        self.soup.save()
        self.assertNotContains(self.client.get(reverse('menu')), 'Soup')

    def test_restaurant_only_drinks_have_a_price_but_no_add_button(self):
        page = self.client.get(reverse('menu')).content.decode()
        self.assertIn('<h4>House Red</h4>', page)
        self.assertIn('In the restaurant only', page)
        self.assertNotIn('data-id="house-red"', page)
        self.assertNotIn('Add House Red', page)

    def test_homepage_shows_only_featured_dishes(self):
        page = self.client.get(reverse('home'))
        self.assertContains(page, '<h3>Steak</h3>')
        self.assertNotContains(page, '<h3>Soup</h3>')

    def test_other_pages_load(self):
        for name in ('track', 'staff', 'credits'):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)


class ModelTests(MenuTestCase):
    def test_slugs_are_made_from_the_name_and_kept_unique(self):
        again = MenuItem.objects.create(name='Steak', category=self.mains, price=1)
        self.assertEqual(self.steak.slug, 'steak')
        self.assertEqual(again.slug, 'steak-2')

    def test_big_uploads_are_shrunk_to_a_jpeg(self):
        item = MenuItem(name='Big photo', category=self.mains, price=1, photo=png(3000, 2000))
        item.save()
        self.assertTrue(item.photo.name.endswith('.jpg'))
        self.assertEqual((item.photo_width, item.photo_height), (PHOTO_MAX_SIDE, round(PHOTO_MAX_SIDE * 2 / 3)))


class AdminTests(MenuTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(User.objects.create_superuser('manager', 'm@example.com', 'pw'))

    def test_admin_pages_load(self):
        for url in (reverse('admin:menu_menuitem_changelist'), reverse('admin:menu_menuitem_add'),
                    reverse('admin:menu_menuitem_change', args=[self.steak.pk]), reverse('admin:menu_category_changelist')):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_price_can_be_changed_from_the_list(self):
        items = list(MenuItem.objects.order_by('category__position', 'position', 'name'))
        data = {'form-TOTAL_FORMS': len(items), 'form-INITIAL_FORMS': len(items), '_save': 'Save'}
        for i, item in enumerate(items):
            data.update({f'form-{i}-id': item.pk, f'form-{i}-price': '30.00' if item == self.steak else item.price,
                         f'form-{i}-available': 'on', f'form-{i}-on_menu': 'on'})
            if item.featured:
                data[f'form-{i}-featured'] = 'on'
        self.client.post(reverse('admin:menu_menuitem_changelist'), data)
        self.steak.refresh_from_db()
        self.assertEqual(self.steak.price, Decimal('30.00'))
