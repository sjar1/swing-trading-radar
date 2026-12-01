"""Offline security tests: never contact Alpaca."""
import unittest
from unittest.mock import patch
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport


class FakeResponse:
    status = 200
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, n): return b'{"id":"paper-test"}'


class FakeOpener:
    def __init__(self): self.calls = []
    def open(self, request, timeout):
        self.calls.append((request, timeout))
        return FakeResponse()


class AuthenticatedPaperGetTests(unittest.TestCase):
    def test_credentials_required(self):
        for key, secret in [("", "s"), ("k", ""), (None, "s")]:
            with self.assertRaises(PaperReadOnlyBlocked):
                make_authenticated_paper_transport(key, secret)

    def test_reject_writes_production_hosts_and_redirect_tricks(self):
        with patch("intraday_alpaca_paper_authenticated_get.build_opener", return_value=FakeOpener()):
            transport = make_authenticated_paper_transport("key", "secret")
            for method, url in [
                ("POST", "https://paper-api.alpaca.markets/v2/orders"),
                ("GET", "https://api.alpaca.markets/v2/orders"),
                ("GET", "https://paper-api.alpaca.markets.evil.test/v2/account"),
                ("GET", "http://paper-api.alpaca.markets/v2/account"),
                ("GET", "https://paper-api.alpaca.markets/v2/orders/123"),
            ]:
                with self.subTest(method=method, url=url):
                    with self.assertRaises(PaperReadOnlyBlocked):
                        transport(method, url)

    def test_get_with_auth_headers_and_bounded_timeout(self):
        fake = FakeOpener()
        with patch("intraday_alpaca_paper_authenticated_get.build_opener", return_value=fake):
            transport = make_authenticated_paper_transport("key", "secret", timeout=5)
            self.assertEqual(transport("GET", "https://paper-api.alpaca.markets/v2/account")["id"], "paper-test")
            request, timeout = fake.calls[0]
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(timeout, 5)
            self.assertEqual(request.get_header("Apca-api-key-id"), "key")

    def test_network_error_redacts_diagnostics(self):
        class Broken:
            def open(self, request, timeout):
                raise RuntimeError("secret leaked by upstream")
        with patch("intraday_alpaca_paper_authenticated_get.build_opener", return_value=Broken()):
            transport = make_authenticated_paper_transport("key", "secret")
            with self.assertRaisesRegex(PaperReadOnlyBlocked, "^paper_read_failed$") as ctx:
                transport("GET", "https://paper-api.alpaca.markets/v2/account")
            self.assertIsNone(ctx.exception.__cause__)


if __name__ == "__main__":
    unittest.main()
