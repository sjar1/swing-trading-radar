"""Disposable PostgreSQL concurrency test for heartbeat replay sequence serialization."""
import concurrent.futures
import hashlib
import hmac
import os
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path

from intraday_authenticated_heartbeat_envelope import canonical, EnvelopeBlocked
from intraday_heartbeat_durable_replay import accept_disposable

SECRET=b"disposable-concurrency-test-secret-32bytes"
NOW=datetime.now(timezone.utc)
PRODUCER="concurrent-disposable-producer"

def envelope(seq):
    return {"version":1,"producer_id":PRODUCER,"sequence":seq,
            "observed_at":NOW.isoformat(),"evidence":{"healthy":False}}

def submit(url,seq,barrier):
    import psycopg
    payload=envelope(seq)
    signature=hmac.new(SECRET,canonical(payload),hashlib.sha256).hexdigest()
    with psycopg.connect(url,connect_timeout=5) as connection:
        barrier.wait(timeout=15)
        try:
            result=accept_disposable(connection,payload,signature,secret=SECRET,
                expected_producer=PRODUCER,now=NOW)
            return ("accepted",seq,result["execution_enabled"])
        except EnvelopeBlocked:
            return ("rejected",seq,False)

class ConcurrentReplayTests(unittest.TestCase):
    def test_duplicate_sequence_exactly_one_wins(self):
        self.assertEqual(os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE"),"YES")
        url=os.environ["INTRADAY_HEARTBEAT_TEST_DATABASE_URL"]
        self.assertIn("@localhost:",url)
        import psycopg
        with psycopg.connect(url,connect_timeout=5) as connection:
            with connection.cursor() as cur:
                cur.execute(Path("intraday_heartbeat_replay_disposable.sql").read_text())
                cur.execute("DELETE FROM intraday_paper.heartbeat_replay_watermarks WHERE producer_id=%s",(PRODUCER,))
            connection.commit()
        barrier=threading.Barrier(2)
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            futures=[executor.submit(submit,url,1,barrier) for _ in range(2)]
            outcomes=[future.result(timeout=25) for future in futures]
        self.assertEqual(sorted(x[0] for x in outcomes),["accepted","rejected"])
        self.assertTrue(all(x[2] is False for x in outcomes))
        with psycopg.connect(url,connect_timeout=5) as connection:
            with connection.cursor() as cur:
                cur.execute("SELECT last_sequence FROM intraday_paper.heartbeat_replay_watermarks WHERE producer_id=%s",(PRODUCER,))
                self.assertEqual(cur.fetchone()[0],1)
    def test_older_sequence_cannot_replace_newer(self):
        url=os.environ["INTRADAY_HEARTBEAT_TEST_DATABASE_URL"]
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            barrier=threading.Barrier(2)
            futures=[executor.submit(submit,url,n,barrier) for n in (3,2)]
            outcomes=[f.result(timeout=25) for f in futures]
        self.assertIn(("accepted",3,False),outcomes)
        import psycopg
        with psycopg.connect(url,connect_timeout=5) as connection:
            with connection.cursor() as cur:
                cur.execute("SELECT last_sequence FROM intraday_paper.heartbeat_replay_watermarks WHERE producer_id=%s",(PRODUCER,))
                self.assertEqual(cur.fetchone()[0],3)
if __name__=="__main__":unittest.main()
