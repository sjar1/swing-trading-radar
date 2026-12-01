import unittest
from intraday_swing_paper_readonly_audit import audit
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked


class SwingAuditTests(unittest.TestCase):
    def test_no_opt_in_blocks_before_transport(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            audit(env={"INTRADAY_PAPER_ORDERS": "0"},
                  transport_factory=lambda *args: self.fail("unexpected connection"))
    def test_reject_same_account(self):
        env = {"INTRADAY_PAPER_ORDERS": "0", "SWING_PAPER_READONLY_AUDIT": "YES",
               "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID": "same",
               "APCA_API_KEY_ID": "fake", "APCA_API_SECRET_KEY": "fake"}
        calls = []
        def factory(*args):
            def get(method, url):
                calls.append((method, url))
                return {"id": "same"}
            return get
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "swing_credentials_match_intraday_account"):
            audit(env=env, transport_factory=factory)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "GET")


if __name__ == "__main__":
    unittest.main()
