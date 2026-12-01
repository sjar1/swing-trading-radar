import unittest
from intraday_production_evidence_adapter import assess_diagnostics
from intraday_launch_readiness import ReadinessEvidenceError

def sample():
    return (
        {"status":"identity_verified_read_only","account_identity_verified":True,"entry_permitted":False,"execution_enabled":False,"broker_writes":0},
        {"status":"bounded_history_observed","requested_window_covered":True,"window_count":24,"entry_permitted":False,"execution_enabled":False,"broker_writes":0},
        {"problems":[],"durable_session_blocked":True,"safe_to_trade":False,"execution_enabled":False},
        {"status":"durable_schema_readable","unblocked_session_count":0,"execution_enabled":False,"database_writes_committed":0}
    )

class AdapterTests(unittest.TestCase):
    def test_clean_diagnostics_still_block(self):
        a,b,c,d=sample()
        r=assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)
        self.assertFalse(r["execution_enabled"])
        self.assertIn("account_lifetime_history_verified",r["remaining_blockers"])
        self.assertIn("persisted_heartbeat_verified",r["remaining_blockers"])
        self.assertTrue(r["daily_reconciliation_observed"])
    def test_reject_unblocked_session(self):
        a,b,c,d=sample();c["durable_session_blocked"]=False
        with self.assertRaises(ReadinessEvidenceError): assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)
    def test_reject_broker_write(self):
        a,b,c,d=sample();b["broker_writes"]=1
        with self.assertRaises(ReadinessEvidenceError): assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)
    def test_reject_missing_history(self):
        a,b,c,d=sample();b["requested_window_covered"]=False
        with self.assertRaises(ReadinessEvidenceError): assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)
    def test_reject_conflicts(self):
        a,b,c,d=sample();c["problems"]=["untracked_order"]
        with self.assertRaises(ReadinessEvidenceError): assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)
    def test_reject_unreadable_schema(self):
        a,b,c,d=sample();d["status"]="blocked"
        with self.assertRaises(ReadinessEvidenceError): assess_diagnostics(identity=a,backfill=b,reconciliation=c,schema=d)

if __name__ == "__main__": unittest.main()
