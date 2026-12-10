"""Tests for the site-wide parts: finding visitors' IP addresses behind a proxy, and the error pages."""
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from .proxy import client_ip


class ClientIpTests(SimpleTestCase):
    def ip(self, forwarded=None, **meta):
        if forwarded is not None:
            meta['HTTP_X_FORWARDED_FOR'] = forwarded
        return client_ip(RequestFactory().get('/', REMOTE_ADDR='10.0.0.1', **meta))

    @override_settings(PROXY_COUNT=0)
    def test_no_proxy_ignores_the_header(self):
        self.assertEqual(self.ip('6.6.6.6'), '10.0.0.1')  # anyone can send the header: not trusted here

    @override_settings(PROXY_COUNT=1)
    def test_one_proxy_uses_the_address_it_added(self):
        self.assertEqual(self.ip('203.0.113.5'), '203.0.113.5')
        self.assertEqual(self.ip('6.6.6.6, 203.0.113.5'), '203.0.113.5')  # the visitor's made-up entry is skipped
        self.assertEqual(self.ip(), '10.0.0.1')

    @override_settings(PROXY_COUNT=2)
    def test_two_proxies(self):
        self.assertEqual(self.ip('6.6.6.6, 203.0.113.5, 10.1.1.1'), '203.0.113.5')


class ErrorPageTests(TestCase):
    def test_missing_page(self):
        response = self.client.get('/no-such-page/')
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "We couldn't find that page", status_code=404)
