"""The site's addresses."""
from django.conf import settings
from django.contrib import admin
from django.templatetags.static import static as static_url
from django.urls import include, path, re_path
from django.views.static import serve
from django.views.generic import RedirectView, TemplateView

from menu import views as menu_views


class FaviconView(RedirectView):
    # looked up on each visit, not when this file loads: on the live site the address has the
    # file's fingerprint in it, which collectstatic works out (and changes when the icon does)
    permanent = False

    def get_redirect_url(self, *args, **kwargs):
        return static_url('images/favicon.svg')

urlpatterns = [
    path('', menu_views.home, name='home'),
    path('menu/', menu_views.menu, name='menu'),
    path('', include('orders.urls')),  # the tracking page and the orders API
    path('', include('staff.urls')),   # the staff board, its sign-in and its API
    path('credits/', TemplateView.as_view(template_name='credits.html'), name='credits'),
    path('admin/', admin.site.urls),
    # browsers ask for /favicon.ico on pages that don't name an icon (the admin's)
    path('favicon.ico', FaviconView.as_view()),
]

if not settings.MEDIA_ON_S3:
    # uploaded photos kept on the server's disk (media/ while developing): Django hands them out.
    # Fine for a menu's worth of photos; on the live site, S3-style storage serves them instead.
    urlpatterns += [re_path(r'^media/(?P<path>.+)$', serve, {'document_root': settings.MEDIA_ROOT})]
