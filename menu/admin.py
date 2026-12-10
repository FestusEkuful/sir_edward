"""The admin panel for the menu (/admin/). Prices and the switches can be changed straight from the list."""
from django import forms
from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .models import Category, MenuItem

admin.site.site_header = "Sir Edward's admin"
admin.site.site_title = "Sir Edward's admin"
admin.site.index_title = 'Manage the restaurant'


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'section', 'online_ordering', 'position', 'item_count')
    list_editable = ('online_ordering', 'position')
    list_filter = ('section',)

    @admin.display(description='items')
    def item_count(self, obj):
        return obj.items.count()


class MenuItemForm(forms.ModelForm):
    """The photo's framing is set with sliders; admin-preview.js shows the result as they move."""
    class Meta:
        model = MenuItem
        fields = '__all__'
        widgets = {
            'focus_x': forms.NumberInput(attrs={'type': 'range', 'min': 0, 'max': 100, 'step': 1}),
            'focus_y': forms.NumberInput(attrs={'type': 'range', 'min': 0, 'max': 100, 'step': 1}),
            'zoom': forms.NumberInput(attrs={'type': 'range', 'min': 1, 'max': 3, 'step': 0.05}),
        }


@admin.register(MenuItem)
class MenuItemAdmin(admin.ModelAdmin):
    form = MenuItemForm
    list_display = ('thumb', 'name', 'category', 'price', 'available', 'featured', 'on_menu')
    list_display_links = ('thumb', 'name')
    list_editable = ('price', 'available', 'featured', 'on_menu')
    list_filter = ('category__section', 'category', 'available', 'featured', 'on_menu')
    list_select_related = ('category',)
    list_per_page = 100
    search_fields = ('name', 'description')
    actions = ('mark_sold_out', 'mark_available')
    fieldsets = (
        (None, {'fields': ('name', 'slug', 'category', 'description', 'price')}),
        ('Photo', {'fields': ('photo', 'preview', 'focus_x', 'focus_y', 'zoom', 'photo_alt'),
                   'description': 'Food shows on a round plate on the menu page and on a card on the homepage. '
                                  'Move the sliders to choose which part of the photo stays in view.'}),
        ('On the site', {'fields': ('on_menu', 'available', 'featured', 'position')}),
    )

    class Media:
        css = {'all': ('menu/admin-preview.css',)}
        js = ('menu/admin-preview.js',)

    # the slug is what orders refer to, so it is set once, when the item is created
    def get_readonly_fields(self, request, obj=None):
        return ('preview', 'slug') if obj else ('preview',)

    def get_prepopulated_fields(self, request, obj=None):
        return {} if obj else {'slug': ('name',)}

    @admin.display(description='')
    def thumb(self, obj):
        if not obj.photo:
            return mark_safe('<span class="sx-thumb sx-thumb--none"></span>')
        return format_html('<img class="sx-thumb" src="{}" alt="" style="object-position: {}% {}%">', obj.photo.url, obj.focus_x, obj.focus_y)

    @admin.display(description='Preview')
    def preview(self, obj):
        src = obj.photo.url if obj and obj.photo else ''
        return format_html(
            '<div class="sx-preview" data-preview data-empty="{}">'
            '<figure><div class="sx-plate"><div class="sx-food"><img data-src-target src="{}" alt="" style="{}"></div></div><figcaption>Menu page</figcaption></figure>'
            '<figure><div class="sx-card"><img data-src-target src="{}" alt="" style="{}"></div><figcaption>Homepage card</figcaption></figure>'
            '<p class="sx-none">Choose a photo above to see how it will look.</p>'
            '</div>',
            '' if src else '1', src, obj.photo_style if obj else '', src, obj.photo_style if obj else '')

    @admin.action(description='Mark selected items as sold out')
    def mark_sold_out(self, request, queryset):
        n = queryset.update(available=False)
        self.message_user(request, f'{n} marked as sold out. They show "Sold out today" on the menu.')

    @admin.action(description='Mark selected items as available')
    def mark_available(self, request, queryset):
        n = queryset.update(available=True)
        self.message_user(request, f'{n} marked as available again.')
