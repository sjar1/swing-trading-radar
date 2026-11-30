"""Offline account-isolation preflight for manually authorized blocked session initialization."""
import unittest
from intraday_guarded_blocked_bootstrap import ensure_distinct_accounts

class GuardedBootstrapTests(unittest.TestCase):
    def test_distinct_paper_accounts_pass_identity_gate(self):
        self.assertTrue(ensure_distinct_accounts("intraday-account-1","swing-account-2"))

    def test_shared_paper_account_fails_closed(self):
        with self.assertRaisesRegex(ValueError,"shared_paper_account_blocked"):
            ensure_distinct_accounts("same-account","same-account")

    def test_missing_identifiers_fail_closed(self):
        for left,right in ((None,"swing"),("intraday",None),("","swing"),("intraday","")):
            with self.subTest(left=left,right=right):
                with self.assertRaises(ValueError):
                    ensure_distinct_accounts(left,right)

if __name__=="__main__":
    unittest.main()
