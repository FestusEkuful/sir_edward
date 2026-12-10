"""The homepage and the menu page, built from the menu in the database."""
from django.db.models import Prefetch
from django.shortcuts import render

from .models import Category, MenuItem

SPECIALS_MAX = 6  # the homepage grid shows three a row


def home(request):
    specials = MenuItem.objects.listed().filter(featured=True, category__section=Category.FOOD)[:SPECIALS_MAX]
    return render(request, 'home.html', {'specials': specials})


def menu(request):
    listed = MenuItem.objects.listed()
    dishes = listed.filter(category__section=Category.FOOD)
    # each drinks group with its items, in two queries rather than one per group
    drink_groups = [
        group for group in Category.objects.filter(section=Category.DRINKS)
            .prefetch_related(Prefetch('items', queryset=listed, to_attr='listed_items'))
        if group.listed_items
    ]
    return render(request, 'menu.html', {'dishes': dishes, 'drink_groups': drink_groups})
