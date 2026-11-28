"""Testes do encaminhamento Render sem banco ou credenciais reais."""
import importlib
import io
import json
import os
from email.message import Message
import secrets
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from proxy_identity import proxy_headers, verified_client_ip
from render_proxy import create_proxy


class Reply(io.BytesIO):
    def __init__(self, body=b'{"ok":true}', status=200, headers=()):
        super().__init__(body)
        self.code = status
        self.headers = Message()
        self.headers['Content-Type'] = 'application/json'
        for name, value in headers:
            self.headers[name] = value


class RenderProxyTests(unittest.TestCase):
    def setUp(self):
        self.secret = secrets.token_hex(24)
        self.environment = patch.dict(os.environ, {
            'SHARED_SECRET': self.secret, 'UPSTREAM_API_URL': 'https://origin.example',
            'API_MODE': 'proxy',
        })
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.client = create_proxy().test_client()

    def test_body_authorization_and_query_are_forwarded(self):
        opener = Mock()
        opener.open.return_value = Reply(status=201)
        with patch('render_proxy.build_opener', return_value=opener):
            response = self.client.post('/admin/devices/create?version=1%2B2',
                                        data=b'{"device_id":"fixture"}',
                                        headers={'Authorization': 'Bearer fixture', 'Content-Type': 'application/json',
                                                 'X-API-Key': 'fixture', 'CF-Connecting-IP': '192.0.2.1',
                                                 'X-Forwarded-For': '203.0.113.9', 'X-EPR-Proxy-IP': '192.0.2.2'})
        outbound = opener.open.call_args.args[0]
        headers = dict(outbound.header_items())
        self.assertEqual(response.status_code, 201)
        self.assertEqual(outbound.full_url, 'https://origin.example/admin/devices/create?version=1%2B2')
        self.assertEqual(outbound.data, b'{"device_id":"fixture"}')
        self.assertEqual(headers['Authorization'], 'Bearer fixture')
        identity = {k.lower(): v for k, v in headers.items()}
        signed = {key: identity[key.lower()] for key in ('X-EPR-Proxy-IP', 'X-EPR-Proxy-Time', 'X-EPR-Proxy-Signature')}
        self.assertEqual(verified_client_ip(signed, self.secret), '203.0.113.9')
        self.assertNotIn('cf-connecting-ip', identity)
        self.assertEqual(outbound.get_method(), 'POST')

    def test_status_cookies_and_encoding_are_preserved(self):
        reply = Reply(b'fixture', 403, [('Set-Cookie', 'one=x'), ('Set-Cookie', 'two=y'),
                                      ('Content-Encoding', 'gzip'), ('Connection', 'close')])
        with patch('render_proxy.build_opener') as build:
            build.return_value.open.return_value = reply
            response = self.client.get('/verify')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data, b'fixture')
        self.assertEqual(response.headers.getlist('Set-Cookie'), ['one=x', 'two=y'])
        self.assertEqual(response.headers['Content-Encoding'], 'gzip')
        self.assertNotIn('Connection', response.headers)

    def test_upstream_http_error_passes_through(self):
        error = HTTPError('https://origin.example', 401, 'Unauthorized',
                          {'Content-Type': 'application/json'}, io.BytesIO(b'{"error":"fixture"}'))
        with patch('render_proxy.build_opener') as build:
            build.return_value.open.side_effect = error
            result = self.client.get('/admin/devices')
        self.assertEqual(result.status_code, 401)
        self.assertEqual(result.json, {'error': 'fixture'})

    def test_network_failure_does_not_repeat_post(self):
        with patch('render_proxy.build_opener') as build:
            build.return_value.open.side_effect = URLError('fixture')
            result = self.client.post('/admin/devices/create', json={})
            build.return_value.open.assert_called_once()
        self.assertEqual(result.status_code, 502)

    def test_loops_and_insecure_upstream_are_rejected(self):
        self.assertEqual(self.client.get('/ping', headers={'Host': 'origin.example'}).status_code, 503)
        with patch.dict(os.environ, {'UPSTREAM_API_URL': 'http://origin.example'}):
            with self.assertRaises(RuntimeError):
                create_proxy()

    def test_unsigned_modified_and_expired_identity_are_ignored(self):
        headers = proxy_headers(self.secret, '2001:db8::1')
        self.assertEqual(verified_client_ip(headers, self.secret), '2001:db8::1')
        self.assertIsNone(verified_client_ip(headers, 'other'))
        headers['X-EPR-Proxy-Time'] = '1'
        self.assertIsNone(verified_client_ip(headers, self.secret))
        self.assertIsNone(verified_client_ip({}, self.secret))

    def test_wsgi_starts_without_database_configuration(self):
        sys.modules.pop('render_wsgi', None)
        with patch.dict(os.environ, {'MYSQL_HOST': 'disabled.example', 'MYSQL_PORT': 'invalid', 'MYSQL_SSL_ENABLED': 'true'}):
            with patch.dict(sys.modules, {'config': None, 'db': None}):
                module = importlib.import_module('render_wsgi')
                self.assertIsNotNone(module.app)
        sys.modules.pop('render_wsgi', None)


if __name__ == '__main__':
    unittest.main()
