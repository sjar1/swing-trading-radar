import hashlib
import hmac
import unittest
from datetime import datetime,timezone,timedelta
from intraday_authenticated_heartbeat_envelope import canonical,verify,EnvelopeBlocked

SECRET=b"test-only-secret-32-bytes-long-1234567890"
NOW=datetime(2026,12,1,15,0,tzinfo=timezone.utc)
def envelope():
    return dict(version=1,producer_id="reconciler-test",sequence=5,observed_at=NOW.isoformat(),evidence={"status":"unknown"})
def sign(p):
    return hmac.new(SECRET,canonical(p),hashlib.sha256).hexdigest()
def check(p,sig=None,**kwargs):
    return verify(p,sig or sign(p),secret=SECRET,expected_producer="reconciler-test",last_sequence=4,now=NOW,**kwargs)
class EnvelopeTests(unittest.TestCase):
    def test_valid_signature_still_blocks_trading(self):
        r=check(envelope())
        self.assertTrue(r["signature_verified"])
        self.assertFalse(r["heartbeat_healthy"])
        self.assertFalse(r["execution_enabled"])
    def test_tampering_rejected(self):
        p=envelope();s=sign(p);p["evidence"]["status"]="healthy"
        with self.assertRaises(EnvelopeBlocked):check(p,s)
    def test_replay_rejected(self):
        p=envelope();p["sequence"]=4
        with self.assertRaises(EnvelopeBlocked):check(p)
    def test_wrong_producer_rejected(self):
        p=envelope();p["producer_id"]="other"
        with self.assertRaises(EnvelopeBlocked):check(p)
    def test_stale_rejected(self):
        p=envelope();p["observed_at"]=(NOW-timedelta(minutes=5)).isoformat()
        with self.assertRaises(EnvelopeBlocked):check(p)
    def test_future_rejected(self):
        p=envelope();p["observed_at"]=(NOW+timedelta(seconds=1)).isoformat()
        with self.assertRaises(EnvelopeBlocked):check(p)
    def test_short_secret_rejected(self):
        p=envelope()
        with self.assertRaises(EnvelopeBlocked):
            verify(p,sign(p),secret=b"weak",expected_producer="reconciler-test",last_sequence=4,now=NOW)
    def test_extra_fields_rejected(self):
        p=envelope();p["unexpected"]="x"
        with self.assertRaises(EnvelopeBlocked):check(p)
if __name__=="__main__":unittest.main()
