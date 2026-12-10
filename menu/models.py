"""The menu: categories, and the dishes and drinks in them. Everything here is edited in the admin."""
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.text import slugify
from PIL import Image, ImageOps

PHOTO_MAX_SIDE = 1600  # uploads bigger than this are scaled down, so pages stay quick to load


class Category(models.Model):
    FOOD, DRINKS = 'food', 'drinks'
    SECTIONS = [(FOOD, 'Food'), (DRINKS, 'Drinks')]

    name = models.CharField(max_length=60)
    section = models.CharField(max_length=10, choices=SECTIONS, default=FOOD,
        help_text='Food shows as plates in one grid on the menu page; drinks are listed in groups under their category name.')
    note = models.CharField(max_length=120, blank=True,
        help_text='Optional line under a drinks group, e.g. "Served in the restaurant only".')
    online_ordering = models.BooleanField('can be ordered online', default=True,
        help_text='Untick for things served in the restaurant only: they are listed with their price but have no + button.')
    position = models.PositiveIntegerField(default=0, help_text='Lower numbers come first.')

    class Meta:
        ordering = ['section', 'position', 'name']
        verbose_name_plural = 'categories'

    def __str__(self):
        return self.name


class MenuItemQuerySet(models.QuerySet):
    def listed(self):
        """What customers see: items switched on, in menu order."""
        return self.filter(on_menu=True).select_related('category').order_by('category__position', 'position', 'name')


class MenuItem(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name='items')
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=40, unique=True,
        help_text='The ordering system\'s name for this item. Filled in from the name; it can\'t be changed later.')
    description = models.CharField(max_length=160, blank=True)
    price = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(Decimal('0'))])

    photo = models.ImageField(upload_to='dishes/', blank=True, width_field='photo_width', height_field='photo_height')
    photo_width = models.PositiveIntegerField(null=True, blank=True, editable=False)
    photo_height = models.PositiveIntegerField(null=True, blank=True, editable=False)
    photo_alt = models.CharField('photo description', max_length=160, blank=True,
        help_text='What the photo shows, for people using screen readers. Leave empty to use the item\'s name.')
    focus_x = models.PositiveSmallIntegerField('focus across', default=50, validators=[MaxValueValidator(100)],
        help_text='Which part of the photo stays in view: 0 is the left edge, 100 the right.')
    focus_y = models.PositiveSmallIntegerField('focus down', default=50, validators=[MaxValueValidator(100)],
        help_text='0 is the top edge, 100 the bottom.')
    zoom = models.DecimalField(max_digits=3, decimal_places=2, default=Decimal('1.15'),
        validators=[MinValueValidator(Decimal('1')), MaxValueValidator(Decimal('3'))],
        help_text='How close the plate on the menu page shows the food (1 to 3).')

    on_menu = models.BooleanField('on the menu', default=True, help_text='Untick to take it off the menu without deleting it.')
    available = models.BooleanField(default=True, help_text='Untick when it has sold out: it shows "Sold out today" and can\'t be ordered.')
    featured = models.BooleanField('on the homepage', default=False, help_text='Show it under "Our Chef\'s Specials" on the homepage.')
    position = models.PositiveIntegerField(default=0, help_text='Order within its category. Lower numbers come first.')

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = MenuItemQuerySet.as_manager()

    class Meta:
        ordering = ['category__position', 'position', 'name']

    def __str__(self):
        return self.name

    @property
    def can_order(self):
        return self.available and self.category.online_ordering

    @property
    def photo_style(self):
        """The CSS that frames the photo: where its focus is and, on the menu's plates, how close."""
        return f'--pos: {self.focus_x}% {self.focus_y}%; --z: {self.zoom}'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._free_slug()
        if self.photo and not self.photo._committed:  # a photo that has just been uploaded
            smaller = _shrink(self.photo)
            if smaller:
                self.photo.save(smaller.name, smaller, save=False)
        super().save(*args, **kwargs)

    def _free_slug(self):
        base = slugify(self.name)[:36] or 'item'
        slug, n = base, 2
        while MenuItem.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug


def _shrink(upload):
    """A JPEG no bigger than PHOTO_MAX_SIDE, or None when the upload is already a small enough JPEG."""
    upload.seek(0)
    img = Image.open(upload)
    img = ImageOps.exif_transpose(img)  # phone photos store their rotation separately: apply it
    if max(img.size) <= PHOTO_MAX_SIDE and img.format == 'JPEG':
        upload.seek(0)
        return None
    img.thumbnail((PHOTO_MAX_SIDE, PHOTO_MAX_SIDE))
    if img.mode != 'RGB':
        # transparent parts (PNGs) become the colour of the plate
        rgba = img.convert('RGBA')
        img = Image.new('RGB', rgba.size, (29, 26, 24))
        img.paste(rgba, mask=rgba.getchannel('A'))
    out = BytesIO()
    img.save(out, 'JPEG', quality=85, optimize=True, progressive=True)
    return ContentFile(out.getvalue(), name=Path(upload.name).stem + '.jpg')
