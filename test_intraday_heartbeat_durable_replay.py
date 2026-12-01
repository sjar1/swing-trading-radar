import hmac
import hashlib
import os
import unittest
from datetime import datetime,timezone
from pathlib import Path
from intraday_authenticated_heartbeat_envelope import canonical,EnvelopeBlocked
from intraday_heartbeat_durable_replay import accept_disposable

NOW=datetime.now(timezone.utc)
SECRET=b"disposable-only-32-byte-signing-secret-0001"
def envelope(n):
    return dict(version=1,producer_id="disposable-reconciler",sequence=n,
                observed_at=NOW.isoformat(),evidence={"healthy":False})
def signature(p):
    return hmac.new(SECRET,canonical(p),hashlib.sha256).hexdigest()
class DurableReplayTest(unittest.TestCase):
    def test_persists_across_connections_and_rejects_tampering(self):
        self.assertEqual(os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE"),"YES")
        url=os.environ["INTRADAY_HEARTBEAT_TEST_DATABASE_URL"]
        self.assertIn("@localhost:",url)
        import psycopg
        with psycopg.connect(url,connect_timeout=5) as c:
            with c.cursor() as cur:
                cur.execute(Path("intraday_heartbeat_replay_disposable.sql").read_text())
            c.commit()
            p=envelope(1)
            result=accept_disposable(c,p,signature(p),secret=SECRET,
                expected_producer="disposable-reconciler",now=NOW)
            self.assertTrue(result["durable_replay_watermark_verified"])
            self.assertFalse(result["execution_enabled"])
        # Fresh connection represents process restart.
        with psycopg.connect(url,connect_timeout=5) as c:
            with self.assertRaises(EnvelopeBlocked):
                accept_disposable(c,p,signature(p),secret=SECRET,
                    expected_producer="disposable-reconciler",now=NOW)
            tampered=envelope(2);bad_sig=signature(tampered)
            tampered["evidence"]["healthy"]=True
            with self.assertRaises(EnvelopeBlocked):
                accept_disposable(c,tampered,bad_sig,secret=SECRET,
                    expected_producer="disposable-reconciler",now=NOW)
            valid=envelope(2)
            accept_disposable(c,valid,signature(valid),secret=SECRET,
                expected_producer="disposable-reconciler",now=NOW)
            with c.cursor() as cur:
                cur.execute("SELECT last_sequence FROM intraday_paper.heartbeat_replay_watermarks WHERE producer_id=%s",
                            ("disposable-reconciler",))
                self.assertEqual(cur.fetchone()[0],2)
if __name__=="__main__":unittest.main()
