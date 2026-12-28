"""Synthetic signing/transport tests only; no live auth, no network."""
import base64
import hashlib
import json
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bot2_moomoo_appkey import (HOST, MAX_RESPONSE_BYTES, PilotError, QuotePilot,
                               _REQUESTS, _headers, _signing_bytes)


class AppKeyPilotTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.client = QuotePilot('synthetic-key', self.key, provider_quote_only_verified=True)

    def test_scope_requires_explicit_separate_verification(self):
        for value in (False, None, 'yes', 1):
            with self.subTest(value=value), self.assertRaisesRegex(PilotError, 'scope_not_verified'):
                QuotePilot('synthetic-key', self.key, provider_quote_only_verified=value)

    def test_no_invalid_header_values_or_non_signing_key(self):
        for value in ('', 'fake\r\nHeader: x', 'fake key', None):
            with self.subTest(value=value), self.assertRaises(PilotError):
                QuotePilot(value, self.key, provider_quote_only_verified=True)
        with self.assertRaises(PilotError):
            QuotePilot('synthetic-key', object(), provider_quote_only_verified=True)

    def test_exact_no_body_signature_string(self):
        r = _REQUESTS['DIA']
        self.assertEqual(_signing_bytes(r, 1782357937000),
                         b'1782357937000\nGET\n/api/v1.0/quote/US.DIA/rt-data\nrequest_section=NORMAL\n')
        h = _headers(r, 'synthetic-key', self.key, 1782357937000, 'test_nonce')
        self.key.public_key().verify(base64.b64decode(h['Authorization']), _signing_bytes(r, 1782357937000))
        self.assertEqual(h['X-Nonce'], 'test_nonce')
        self.assertNotIn('Content-Type', h)
        self.assertFalse(h['Authorization'].startswith('Bearer '))

    def test_post_hash_matches_exact_bytes(self):
        r = _REQUESTS['benchmarks']
        self.assertEqual(json.loads(r.body), {'code_list': ['US.DIA','US.SPY','US.QQQ','US.IWM']})
        self.assertEqual(_signing_bytes(r,123), b'123\nPOST\n/api/v1.0/quote/snapshot\n\n' + hashlib.sha256(r.body).hexdigest().encode())
        h = _headers(r, 'synthetic-key', self.key, 123, 'nonce')
        self.key.public_key().verify(base64.b64decode(h['Authorization']), _signing_bytes(r,123))
        self.assertEqual(h['Content-Type'], 'application/json')

    def test_exact_budget_and_paths(self):
        self.assertEqual(set(_REQUESTS), {'permissions','history_quota','subscription_quota','benchmarks','DIA','SPY','QQQ','IWM'})
        with patch('bot2_moomoo_appkey.http.client.HTTPSConnection') as connect:
            for name in ('trade','/api/v1.0/trade/order','https://other.example','AAPL',None,[],'../permissions'):
                with self.assertRaisesRegex(PilotError, 'not_allowlisted'):
                    self.client.read(name)
            connect.assert_not_called()

    def setup_response(self, connect, status=200, raw=b'{"ret_code":0,"data":{}}'):
        conn = connect.return_value
        resp = conn.getresponse.return_value
        resp.status = status
        resp.read.return_value = raw
        return conn, resp

    @patch('bot2_moomoo_appkey.http.client.HTTPSConnection')
    def test_pinned_host_signature_matches_wire(self, connect):
        conn, resp = self.setup_response(connect)
        self.assertEqual(self.client.read('benchmarks'), {'ret_code':0,'data':{}})
        self.assertEqual(connect.call_args.args, (HOST,))
        context = connect.call_args.kwargs['context']
        self.assertTrue(context.check_hostname)
        method, path = conn.request.call_args.args
        body = conn.request.call_args.kwargs['body']; h = conn.request.call_args.kwargs['headers']
        self.assertEqual((method,path,body), ('POST','/api/v1.0/quote/snapshot',_REQUESTS['benchmarks'].body))
        self.key.public_key().verify(base64.b64decode(h['Authorization']), _signing_bytes(_REQUESTS['benchmarks'], int(h['X-Timestamp'])))
        resp.read.assert_called_once_with(MAX_RESPONSE_BYTES+1)
        conn.close.assert_called_once()
        with self.assertRaisesRegex(PilotError,'duplicate'):
            self.client.read('benchmarks')
        self.assertEqual(connect.call_count,1)

    @patch('bot2_moomoo_appkey.time.sleep')
    @patch('bot2_moomoo_appkey.http.client.HTTPSConnection')
    def test_all_eight_and_unique_nonces(self, connect, sleep):
        conn, _ = self.setup_response(connect)
        for name in _REQUESTS:
            self.client.read(name)
        self.assertEqual(connect.call_count,8)
        self.assertEqual(len({c.kwargs['headers']['X-Nonce'] for c in conn.request.call_args_list}),8)
        self.assertGreaterEqual(sleep.call_count,1)
        for name in _REQUESTS:
            with self.assertRaisesRegex(PilotError,'duplicate'):
                self.client.read(name)
        self.assertEqual(connect.call_count,8)

    @patch('bot2_moomoo_appkey.http.client.HTTPSConnection')
    def test_http_errors_no_redirect_retry_or_response_leak(self, connect):
        for status in (301,302,401,403,429,500):
            with self.subTest(status=status):
                connect.reset_mock(); conn, response = self.setup_response(connect,status,b'SECRET')
                client=QuotePilot('synthetic-key',self.key,provider_quote_only_verified=True)
                with self.assertRaisesRegex(PilotError, f'^http_{status}$'):
                    client.read('permissions')
                with self.assertRaisesRegex(PilotError,'pilot_stopped'):
                    client.read('DIA')
                response.read.assert_not_called(); self.assertEqual(connect.call_count,1)

    @patch('bot2_moomoo_appkey.http.client.HTTPSConnection')
    def test_corrupt_or_provider_error_no_secret(self, connect):
        for raw, reason in ((b'not JSON SECRET','transport_or_protocol_error'), (b'{"ret_code":-7,"msg":"SECRET"}','provider_business_error'),(b'{"ret_code":false,"data":{}}','malformed_business_response'), (b'{"ret_code":0,"data":null}','malformed_business_response'),(b'x'*(MAX_RESPONSE_BYTES+1),'response_too_large')):
            with self.subTest(reason=reason):
                self.setup_response(connect, raw=raw)
                client=QuotePilot('synthetic-key',self.key,provider_quote_only_verified=True)
                with self.assertRaisesRegex(PilotError, '^'+reason+'$'):
                    client.read('permissions')
                with self.assertRaisesRegex(PilotError,'pilot_stopped'):
                    client.read('DIA')

    @patch('bot2_moomoo_appkey.http.client.HTTPSConnection')
    def test_transport_failure_sanitized(self, connect):
        connect.side_effect = OSError('SECRET')
        with self.assertRaisesRegex(PilotError,'^transport_or_protocol_error$') as error:
            self.client.read('permissions')
        self.assertIsNone(error.exception.__cause__)
        with self.assertRaisesRegex(PilotError,'pilot_stopped'):
            self.client.read('DIA')


if __name__ == '__main__':
    unittest.main()
