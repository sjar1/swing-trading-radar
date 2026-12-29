import unittest
from bot2_moomoo_incident_recovery import incident,capacity,cleanup_gate,incident_window,cleanup_ack_review,delayed_quota_review

def quota(n):return dict(status='verified',total=300,used=n,remaining=300-n)
def ack(id='bot2-remove-own-session',**kw):
    x=dict(ret_code=0,data=dict(id=id,code=0));x.update(kw);return x
def fixture():
    # Public aggregate diagnostic, no raw data or credentials.
    return dict(stream=dict(frames_received=5064,observed_wire_bytes=33558830,
        cleanup_ack=False,connection_closed=True,
        observation_start='2026-12-29T16:20:00+00:00',observation_end='2026-12-29T16:25:00+00:00'),
        subscription_before=quota(0),subscription_after=quota(60),quota_release_verified=False,
        finished_at='2026-12-29T16:20:49.033452+00:00')

class IncidentTests(unittest.TestCase):
    def test_actual_aggregate_incident(self):
        r=incident(fixture())
        self.assertTrue(r['byte_cap_crossed']);self.assertFalse(r['frame_cap_crossed'])
        self.assertEqual(r['quota_delta'],60);self.assertFalse(r['retry_allowed'])
        w=incident_window(fixture());self.assertEqual(w['max_observed_seconds'],50)
        self.assertEqual(w['max_reached_complete_minute_boundaries'],0)
        self.assertFalse(w['exact_stop_time_known'])
    def test_capacity_only(self):
        self.assertEqual(capacity(100,5,10)['projected_wire_bytes'],7200)
        for v in (False,0,-1,1.5):
            with self.assertRaises(ValueError):capacity(v,5,10)
    def test_no_cleanup_without_all_evidence(self):
        for a,c in ((False,True),(True,False),(False,False)):
            self.assertFalse(cleanup_gate(quota(0),quota(0),own_session_ack=a,connection_closed=c)['cleanup_confirmed'])
        self.assertFalse(cleanup_gate(quota(0),quota(60),own_session_ack=True,connection_closed=True)['cleanup_confirmed'])
        self.assertTrue(cleanup_gate(quota(0),quota(0),own_session_ack=True,connection_closed=True)['cleanup_confirmed'])
        self.assertFalse(cleanup_gate(quota(0),dict(quota(0),used=False),own_session_ack=True,connection_closed=True)['cleanup_confirmed'])
    def test_ack_drains_busy_stream_not_2000_frame_limit(self):
        def frames():
            for i in range(3500):yield {'type':'ORDER_BOOK'},6000
            yield ack('unrelated'),100
            yield ack(),100
        r=cleanup_ack_review(frames())
        self.assertTrue(r['own_session_ack']);self.assertEqual(r['frames'],3502)
    def test_no_matching_ack_or_malformed_or_error(self):
        cases=[(ack('unrelated'),'no_matching_ack'),(ack(skipped=[{}]),'invalid_matching_ack'),
                (ack(ret_code=-3),'business_error'),(ack(ret_code=False),'business_error'),
                ({'type':'unexpected'},'unrecognized_response')]
        for f,reason in cases:
            self.assertEqual(cleanup_ack_review([(f,100)])['status'],reason)
        self.assertFalse(cleanup_ack_review([({'type':'KLINE'},100)]*3,max_frames=2)['own_session_ack'])
        self.assertFalse(cleanup_ack_review([(ack(),100)],max_bytes=10)['own_session_ack'])
    def test_delayed_quota_is_not_ack(self):
        reads=[dict(received_at='2026-12-29T16:21:00+00:00',quota=quota(60)),
               dict(received_at='2026-12-29T16:22:00+00:00',quota=quota(0))]
        r=delayed_quota_review(quota(0),reads,own_session_ack=False,connection_closed=True)
        self.assertTrue(r['latest_quota_restored']);self.assertFalse(r['latest_cleanup_confirmed'])
        self.assertFalse(r['retry_allowed'])
        with self.assertRaises(ValueError):delayed_quota_review(quota(0),reads[::-1],own_session_ack=True,connection_closed=True)

if __name__=='__main__':unittest.main()
