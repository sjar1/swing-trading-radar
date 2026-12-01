import unittest
from intraday_paper_readiness_inventory import build_report
class ReadinessInventoryTests(unittest.TestCase):
    def test_blocked_and_no_trading(self):
        r=build_report()
        self.assertEqual(r["readiness"],"BLOCKED")
        for k in ("production_migration_permitted","independent_reconciliation_verified","certified","entry_permitted","execution_enabled"):
            self.assertIs(r[k],False)
    def test_no_write_claims(self):
        r=build_report()
        self.assertEqual(r["broker_writes"],0)
        self.assertEqual(r["database_writes"],0)
    def test_evidence_is_historical_not_fresh(self):
        r=build_report()
        self.assertGreaterEqual(len(r["evidence"]),7)
        self.assertTrue(all(not e["current_run_status_rechecked"] for e in r["evidence"]))
        self.assertTrue(all(e["url"].startswith("https://github.com/sjar1/swing-trading-radar/actions/runs/") for e in r["evidence"]))
    def test_known_blockers_preserved(self):
        r=build_report()
        self.assertIn("alpaca_lifetime_fill_history_not_verified",r["blockers"])
        self.assertIn("checkpoint_replay_batch_fingerprint_not_persisted",r["blockers"])
        self.assertIn("explicit_paper_pilot_authorization_not_granted",r["blockers"])
    def test_no_secrets_or_identifiers(self):
        import json
        s=json.dumps(build_report())
        for forbidden in ("ALPACA_INTRADAY_API_SECRET","INTRADAY_DATABASE_URL","postgresql://"):
            self.assertNotIn(forbidden,s)
if __name__=="__main__":unittest.main()
