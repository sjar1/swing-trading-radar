import unittest
from datetime import datetime,timezone,timedelta
from intraday_heartbeat_provenance_gate import evaluate,ProvenanceBlocked
NOW=datetime(2026,12,1,15,0,tzinfo=timezone.utc)
def sample():
    return dict(source="independent_reconciliation",observed_at=NOW.isoformat(),
        account_identity_verified=True,broker_snapshot_complete=True,
        durable_intents_verified=True,account_history_complete=True,
        position_attribution_certified=True,unmatched_fills=0,unattributed_positions=0)
class ProvenanceTests(unittest.TestCase):
    def test_all_positive_assertions_still_blocked(self):
        r=evaluate(sample(),now=NOW)
        self.assertFalse(r["heartbeat_healthy"])
        self.assertIn("authenticated_producer_not_verified",r["blockers"])
        self.assertFalse(r["execution_enabled"])
    def test_missing_history(self):
        x=sample();x["account_history_complete"]=False
        self.assertIn("account_history_complete",evaluate(x,now=NOW)["blockers"])
    def test_unknown_source(self):
        x=sample();x["source"]="untrusted"
        with self.assertRaises(ProvenanceBlocked):evaluate(x,now=NOW)
    def test_stale(self):
        x=sample();x["observed_at"]=(NOW-timedelta(minutes=5)).isoformat()
        with self.assertRaises(ProvenanceBlocked):evaluate(x,now=NOW)
    def test_invalid_count(self):
        x=sample();x["unmatched_fills"]=True
        with self.assertRaises(ProvenanceBlocked):evaluate(x,now=NOW)
    def test_future(self):
        x=sample();x["observed_at"]=(NOW+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ProvenanceBlocked):evaluate(x,now=NOW)
if __name__=="__main__":unittest.main()
