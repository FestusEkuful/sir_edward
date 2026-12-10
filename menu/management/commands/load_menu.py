"""`python manage.py load_menu`: fills an empty menu with the dishes and drinks the site started with.

Safe to run again: it only adds what is missing (matched by category name and item slug) and
never changes anything already there, so edits made in the admin are kept.
The slugs match the ids the ordering database (supabase/setup.sql) knows the items by.
"""
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction

from menu.models import Category, MenuItem

PHOTOS = Path(settings.BASE_DIR) / 'assets' / 'images' / 'photos'

# (name, section, position (food first, then drinks), can be ordered online, note)
CATEGORIES = [
    ('Starters', Category.FOOD, 1, True, ''),
    ('Pasta & risotto', Category.FOOD, 2, True, ''),
    ('Mains', Category.FOOD, 3, True, ''),
    ('Desserts', Category.FOOD, 4, True, ''),
    ('Cold drinks', Category.DRINKS, 11, True, ''),
    ('Hot drinks', Category.DRINKS, 12, True, ''),
    ('Wine & beer', Category.DRINKS, 13, False, 'Served in the restaurant only'),
]

# (slug, name, category, price, description, photo, photo description, focus across, focus down, zoom, on the homepage)
DISHES = [
    ('scallops', 'Seared Scallops', 'Starters', '16.90', 'Grilled asparagus, cauliflower purée, cracked black pepper',
     'seared-scallops', 'Three seared scallops on grilled asparagus', 38, 56, '2.70', False),
    ('caprese', 'Caprese Salad', 'Starters', '11.90', 'Vine tomatoes, fresh mozzarella, basil, balsamic glaze',
     'caprese-salad', 'Sliced tomatoes layered with mozzarella and basil leaves', 52, 50, '1.15', False),
    ('carbonara', 'Spaghetti Carbonara', 'Pasta & risotto', '15.90', 'Crispy pancetta, egg yolk, pecorino, black pepper',
     'spaghetti-carbonara', 'Spaghetti carbonara with pancetta and grated cheese on a black plate', 70, 40, '1.45', False),
    ('risotto', 'Truffle Risotto', 'Pasta & risotto', '19.90', 'Arborio rice, parmesan, shaved black truffle',
     'truffle-risotto', 'Creamy risotto topped with shaved black truffle', 50, 42, '1.10', False),
    ('lasagne', 'Baked Beef Lasagne', 'Pasta & risotto', '14.90', 'Slow-cooked beef ragù, béchamel, golden baked cheese',
     'lasagne', 'Beef lasagne baked under golden cheese', 50, 45, '1.45', True),
    ('salmon', 'Pan-Seared Salmon', 'Mains', '22.90', 'Crisp skin, red wine jus, garden leaves',
     'pan-seared-salmon', 'A crisp-skinned salmon fillet on a dark sauce with salad leaves', 44, 60, '1.55', False),
    ('ribeye', 'Grilled Rib-Eye Steak', 'Mains', '24.90', 'Roast potatoes, glazed carrots, buttered sprouts',
     'ribeye-steak', 'Grilled rib-eye steak with roast potatoes, carrots and sprouts', 50, 50, '1.25', True),
    ('chicken', 'Roast Half Chicken', 'Mains', '18.90', 'Herb stuffing, tenderstem broccoli, rich gravy',
     'roast-chicken', 'Roast half chicken with broccoli, stuffing and gravy', 46, 44, '1.60', False),
    ('burger', 'Classic Beef Burger', 'Mains', '12.90', 'Cheddar, lettuce, tomato, red onion, house sauce',
     'beef-burger', 'A cheeseburger with lettuce, tomato and onion', 50, 40, '1.10', True),
    ('cake', 'Chocolate Fudge Cake', 'Desserts', '8.90', 'Vanilla ice cream, warm chocolate sauce',
     'chocolate-fudge-cake', 'A slice of chocolate fudge cake with ice cream and chocolate sauce', 42, 58, '1.70', False),
]

# (slug, name, category, price, description)
DRINKS = [
    ('orange', 'Fresh Orange Juice', 'Cold drinks', '4.50', 'Pressed to order'),
    ('lemonade', 'Homemade Lemonade', 'Cold drinks', '3.90', 'Lemon, fresh mint, a touch of honey'),
    ('icedtea', 'Peach Iced Tea', 'Cold drinks', '3.50', 'Black tea, peach, lemon'),
    ('shake', 'Milkshake', 'Cold drinks', '5.50', 'Vanilla, chocolate or strawberry'),
    ('soda', 'Soft Drinks', 'Cold drinks', '2.90', 'Cola, lemon-lime or ginger ale'),
    ('water', 'Still or Sparkling Water', 'Cold drinks', '3.00', '750 ml bottle'),
    ('espresso', 'Espresso', 'Hot drinks', '2.50', 'Single or double shot'),
    ('cappuccino', 'Cappuccino', 'Hot drinks', '3.80', 'Espresso, steamed milk, foam'),
    ('latte', 'Caffè Latte', 'Hot drinks', '3.80', 'Espresso and silky steamed milk'),
    ('chocolate', 'Hot Chocolate', 'Hot drinks', '4.00', 'Topped with whipped cream'),
    ('tea', 'Tea', 'Hot drinks', '2.80', 'English breakfast, green or mint'),
    ('house-red', 'House Red', 'Wine & beer', '7.50', 'Glass, smooth and fruity'),
    ('house-white', 'House White', 'Wine & beer', '7.50', 'Glass, crisp and dry'),
    ('prosecco', 'Prosecco', 'Wine & beer', '8.50', 'Glass of Italian sparkling wine'),
    ('lager', 'Draught Lager', 'Wine & beer', '6.00', 'Pint, served ice cold'),
    ('pale-ale', 'Craft Pale Ale', 'Wine & beer', '6.50', 'Bottle, citrusy and light'),
]


class Command(BaseCommand):
    help = 'Adds the starting dishes and drinks to the menu. Never changes items already there.'

    @transaction.atomic
    def handle(self, *args, **options):
        cats = {}
        for name, section, position, online, note in CATEGORIES:
            cats[name], _ = Category.objects.get_or_create(
                name=name, defaults={'section': section, 'position': position, 'online_ordering': online, 'note': note})

        added = 0
        for position, (slug, name, cat, price, desc, photo, alt, x, y, zoom, featured) in enumerate(DISHES, 1):
            if MenuItem.objects.filter(slug=slug).exists():
                continue
            item = MenuItem(slug=slug, name=name, category=cats[cat], price=Decimal(price), description=desc,
                            photo_alt=alt, focus_x=x, focus_y=y, zoom=Decimal(zoom), featured=featured, position=position)
            with open(PHOTOS / f'{photo}-960.jpg', 'rb') as f:
                item.photo.save(f'{photo}.jpg', File(f), save=False)
                item.save()
            added += 1

        for position, (slug, name, cat, price, desc) in enumerate(DRINKS, 1):
            _, created = MenuItem.objects.get_or_create(slug=slug, defaults={
                'name': name, 'category': cats[cat], 'price': Decimal(price), 'description': desc, 'position': position})
            added += created

        self.stdout.write(self.style.SUCCESS(f'{added} items added; {MenuItem.objects.count()} on the menu in all.'))
