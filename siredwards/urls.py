"""The site's addresses."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.templatetags.static import static as static_url
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

from menu import views as menu_views

urlpatterns = [
    path('', menu_views.home, name='home'),
    path('menu/', menu_views.menu, name='menu'),
    path('', include('orders.urls')),  # the tracking page and the orders API
    path('', include('staff.urls')),   # the staff board, its sign-in and its API
    path('credits/', TemplateView.as_view(template_name='credits.html'), name='credits'),
    path('admin/', admin.site.urls),
    # browsers ask for /favicon.ico on pages that don't name an icon (the admin's)
    path('favicon.ico', RedirectView.as_view(url=static_url('images/favicon.svg'), permanent=True)),
]

if settings.DEBUG:
    # uploaded photos, served by Django while developing (a live server serves them another way)
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
