"""The visitor's IP address, when the site runs behind the host's proxy.

Without a proxy, Django sees the visitor's address directly (REMOTE_ADDR). Behind one, REMOTE_ADDR
is the proxy's own address, the same for everyone, so the proxy adds the address it got the
request from to the end of the X-Forwarded-For header. With DJANGO_PROXY_COUNT proxies, each adds
one, so the visitor's address is that many places from the end. Anything further left was sent
by the visitor and could be made up, so it is never used.

django-axes uses this to count wrong passwords per address (settings: AXES_CLIENT_IP_CALLABLE).
"""
from django.conf import settings


def client_ip(request):
    count = settings.PROXY_COUNT
    if count:
        hops = [h.strip() for h in request.META.get('HTTP_X_FORWARDED_FOR', '').split(',') if h.strip()]
        if len(hops) >= count:
            return hops[-count]
    return request.META.get('REMOTE_ADDR')
