import unittest
from intraday_heartbeat_schema_discovery import summarize

class DiscoveryTests(unittest.TestCase):
    def test_no_candidates_never_certifies(self):
        r=summarize([("sessions","session_date")])
        self.assertEqual(r["candidate_tables"],[])
        self.assertFalse(r["persisted_heartbeat_verified"])
    def test_candidates_do_not_certify(self):
        r=summarize([("reconciliation_heartbeats","observed_at"),("reconciliation_heartbeats","healthy")])
        self.assertEqual(r["candidate_tables"][0]["timestamp_columns"],["observed_at"])
        self.assertFalse(r["independent_reconciliation_verified"])
        self.assertFalse(r["execution_enabled"])
    def test_invalid_rows_rejected(self):
        for value in (None,[("x",)],[(None,"observed_at")]):
            with self.assertRaises(ValueError): summarize(value)
    def test_no_data_rows_or_secrets(self):
        r=summarize([("health_monitor","last_seen_at")])
        self.assertNotIn("last_seen_at",str(r.get("status")))
        self.assertEqual(r["broker_writes"],0)

if __name__=="__main__": unittest.main()
