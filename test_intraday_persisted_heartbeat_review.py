import unittest
from datetime import datetime, timezone, timedelta
from intraday_persisted_heartbeat_review import review, PersistedHeartbeatBlocked

NOW=datetime(2026,12,1,15,0,tzinfo=timezone.utc)
def record():
    return {"source":"supabase_read_only","persisted":True,"observed_at":(NOW-timedelta(seconds=30)).isoformat(),
            "execution_enabled":False,"broker_writes":0,"database_writes":0}

class PersistedHeartbeatTests(unittest.TestCase):
    def test_fresh_still_blocks_trading(self):
        result=review(record=record(),now=NOW)
        self.assertTrue(result["fresh"])
        self.assertFalse(result["entry_permitted"])
        self.assertFalse(result["independent_reconciliation_certified"])
    def test_stale_is_not_healthy(self):
        r=record()
        r["observed_at"]=(NOW-timedelta(seconds=120)).isoformat()
        self.assertFalse(review(record=r,now=NOW)["fresh"])
    def test_missing_persistence_fails_closed(self):
        r=record()
        r["persisted"]=False
        with self.assertRaises(PersistedHeartbeatBlocked):
            review(record=r,now=NOW)
    def test_future_timestamp_fails_closed(self):
        r=record()
        r["observed_at"]=(NOW+timedelta(seconds=1)).isoformat()
        with self.assertRaises(PersistedHeartbeatBlocked):
            review(record=r,now=NOW)
    def test_write_flag_fails_closed(self):
        for field in ("broker_writes","database_writes"):
            r=record()
            r[field]=1
            with self.assertRaises(PersistedHeartbeatBlocked):
                review(record=r,now=NOW)
    def test_untrusted_source_fails_closed(self):
        r=record()
        r["source"]="unverified"
        with self.assertRaises(PersistedHeartbeatBlocked):
            review(record=r,now=NOW)

if __name__=="__main__":
    unittest.main()
