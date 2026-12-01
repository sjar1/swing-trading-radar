import unittest
from intraday_readonly_reconciliation import reconcile, ReconciliationEvidenceBlocked

def sample():
    return (
        {"status":"bounded_history_observed","requested_window_covered":True,"window_count":2,
         "observed_fill_count":0,"account_history_complete":False,"entry_permitted":False,
         "execution_enabled":False,"broker_writes":0},
        {"requested_window_covered":True,"coverage_gap_detected":False,"observed_window_count":2,
         "account_history_complete":False,"entry_permitted":False,"execution_enabled":False,"broker_writes":0},
        {"status":"SNAPSHOT_NO_VISIBLE_CONFLICT","account_identity_verified":True,
         "open_order_count":0,"position_count":0,"foreign_open_order_ids":[],
         "unmatched_position_symbols":[],"position_attribution_certified":False,
         "safe_to_trade":False,"execution_enabled":False,"broker_writes":0,"database_writes":0}
    )

class ReadOnlyReconciliationTests(unittest.TestCase):
    def test_clean_snapshot_never_certifies_execution(self):
        result=reconcile(*(),backfill=sample()[0],coverage=sample()[1],ownership=sample()[2])
        self.assertFalse(result["entry_permitted"])
        self.assertFalse(result["single_order_pilot_certified"])
        self.assertIn("account_lifetime_history_unverified",result["remaining_blockers"])
    def test_foreign_order_is_counted_not_exposed(self):
        a,b,c=sample()
        c.update(status="OWNERSHIP_CONFLICT_DETECTED",open_order_count=1,foreign_open_order_ids=["sensitive-id"])
        result=reconcile(backfill=a,coverage=b,ownership=c)
        self.assertEqual(result["foreign_open_order_count"],1)
        self.assertNotIn("sensitive-id",str(result))
    def test_rejects_missing_coverage(self):
        a,b,c=sample()
        b["coverage_gap_detected"]=True
        with self.assertRaises(ReconciliationEvidenceBlocked):
            reconcile(backfill=a,coverage=b,ownership=c)
    def test_rejects_window_mismatch(self):
        a,b,c=sample()
        b["observed_window_count"]=1
        with self.assertRaises(ReconciliationEvidenceBlocked):
            reconcile(backfill=a,coverage=b,ownership=c)
    def test_rejects_writes(self):
        for index,key in ((0,"broker_writes"),(1,"broker_writes"),(2,"database_writes")):
            inputs=list(sample())
            inputs[index][key]=1
            with self.assertRaises(ReconciliationEvidenceBlocked):
                reconcile(backfill=inputs[0],coverage=inputs[1],ownership=inputs[2])
    def test_rejects_false_clean_ownership(self):
        a,b,c=sample()
        c["foreign_open_order_ids"]=["hidden"]
        c["open_order_count"]=1
        with self.assertRaises(ReconciliationEvidenceBlocked):
            reconcile(backfill=a,coverage=b,ownership=c)
    def test_fills_and_positions_add_blockers(self):
        a,b,c=sample()
        a["observed_fill_count"]=2
        c["position_count"]=1
        result=reconcile(backfill=a,coverage=b,ownership=c)
        self.assertIn("observed_fills_require_durable_attribution",result["remaining_blockers"])
        self.assertIn("open_exposure_requires_reconciliation",result["remaining_blockers"])

if __name__=="__main__":
    unittest.main()
