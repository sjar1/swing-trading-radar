"""Offline identity probe tests; no real secrets or network calls."""
import unittest
from intraday_alpaca_paper_identity_probe import probe
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked


class IdentityProbeTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "INTRADAY_PAPER_ORDERS": "0",
            "ALPACA_PAPER_READONLY_PROBE": "YES",
            "ALPACA_PAPER_EXPECTED_ACCOUNT_ID": "paper-id",
            "APCA_API_KEY_ID": "fake-key",
            "APCA_API_SECRET_KEY": "fake-secret",
        }

    def test_identity_only_get(self):
        calls = []
        def factory(key, secret):
            self.assertEqual((key, secret), ("fake-key", "fake-secret"))
            def fake(method, url):
                calls.append((method, url))
                return {"id": "paper-id", "account_number": "account-number"}
            return fake
        result = probe(self.env, factory)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "GET")
        self.assertTrue(calls[0][1].endswith("/v2/account"))
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["certified"])

    def test_disabled_without_explicit_opt_in(self):
        for field, value in [
            ("ALPACA_PAPER_READONLY_PROBE", "NO"),
            ("INTRADAY_PAPER_ORDERS", "1"),
            ("ALPACA_PAPER_EXPECTED_ACCOUNT_ID", ""),
        ]:
            env = dict(self.env, **{field: value})
            with self.assertRaises(PaperReadOnlyBlocked):
                probe(env, lambda *args: self.fail("transport must not initialize"))

    def test_wrong_identity_blocks(self):
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "account_identity_mismatch"):
            probe(self.env, lambda *args: lambda method, url: {"id": "other"})

    def test_account_number_identity_supported(self):
        result = probe(self.env, lambda *args: lambda method, url: {"id": "uuid", "account_number": "paper-id"})
        self.assertTrue(result["paper_account_identity_verified"])


if __name__ == "__main__":
    unittest.main()
