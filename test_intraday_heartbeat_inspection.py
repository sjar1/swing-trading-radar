import os
import unittest
from datetime import datetime, timezone, timedelta
from intraday_heartbeat_inspection import assess_row, inspect, HeartbeatInspectionBlocked

NOW=datetime(2026,12,1,15,0,tzinfo=timezone.utc)
def row(**kw):
    x=dict(observed=NOW,healthy=False,identity=False,snapshot=False,intents=False,history=False,attribution=False,unmatched=0,unattributed=0)
    x.update(kw)
    return tuple(x.values())

class InspectionTests(unittest.TestCase):
    def test_missing_fails_closed(self):
        r=assess_row(None,now=NOW)
        self.assertFalse(r["healthy"])
        self.assertFalse(r["entry_permitted"])
    def test_stale_detected(self):
        r=assess_row(row(observed=NOW-timedelta(minutes=5)),now=NOW)
        self.assertIn("heartbeat_stale",r["remaining_blockers"])
    def test_unhealthy_record_reports_blockers(self):
        r=assess_row(row(),now=NOW)
        self.assertIn("account_history_incomplete",r["remaining_blockers"])
        self.assertFalse(r["execution_enabled"])
    def test_healthy_record_still_cannot_authorize(self):
        r=assess_row(row(healthy=True,identity=True,snapshot=True,intents=True,history=True,attribution=True),now=NOW)
        self.assertTrue(r["healthy"])
        self.assertFalse(r["entry_permitted"])
        self.assertFalse(r["independent_reconciliation_certified"])
    def test_future_rejected(self):
        with self.assertRaises(HeartbeatInspectionBlocked):
            assess_row(row(observed=NOW+timedelta(seconds=1)),now=NOW)
    def test_disposable_postgres_inspection(self):
        if os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE") != "YES":
            self.skipTest("disposable database not configured")
        url=os.environ["INTRADAY_HEARTBEAT_TEST_DATABASE_URL"]
        self.assertIn("@localhost:",url)
        import psycopg
        from pathlib import Path
        with psycopg.connect(url,connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(Path("intraday_heartbeat_ledger_disposable.sql").read_text())
                cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                    (source,healthy,unmatched_fills,unattributed_positions)
                    VALUES ('independent_reconciliation',false,0,0)""")
            conn.commit()
            result=inspect(conn,now=datetime.now(timezone.utc))
            self.assertEqual(result["status"],"HEARTBEAT_OBSERVED")
            self.assertFalse(result["healthy"])
            self.assertFalse(result["execution_enabled"])
if __name__=="__main__": unittest.main()
