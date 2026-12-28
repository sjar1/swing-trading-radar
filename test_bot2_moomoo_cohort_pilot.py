import hashlib,json,unittest
from unittest.mock import patch,Mock
from datetime import timedelta
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bot2_moomoo_cohort_pilot import CohortPilot,collect,digest_names,frozen_rosters,REFERENCE
from test_bot2_moomoo_pilot_run import perms,quota
from bot2_moomoo_readonly import BENCHMARKS

N=tuple('T'+chr(65+i//26)+chr(65+i%26) for i in range(500));C=N[:26]
class CohortPilotTests(unittest.TestCase):
    def setUp(self):
        self.p1=patch('bot2_moomoo_cohort_pilot.ROSTER_HASH',digest_names(N));self.p1.start();self.addCleanup(self.p1.stop)
        self.p2=patch('bot2_moomoo_cohort_pilot.COHORT_HASH',digest_names(C));self.p2.start();self.addCleanup(self.p2.stop)
        self.key=Ed25519PrivateKey.generate()
        self.client=CohortPilot('synthetic',self.key,N,C,provider_quote_only_verified=True)
    def test_exact_requests_frozen_only(self):
        self.assertEqual(len(self.client._requests),35)
        self.assertEqual([len(v) for v in self.client.snapshot_batches],[400,104])
        self.assertEqual(self.client.minute_symbols,BENCHMARKS+C)
        self.assertEqual(set(json.loads(self.client._requests['snapshot_0'].body)['code_list']),{'US.'+s for s in N[:400]})
        self.assertEqual(self.client._minimum_interval_seconds,1.25)
        with self.assertRaises(ValueError):CohortPilot('synthetic',self.key,N,C[::-1],provider_quote_only_verified=True)
        with self.assertRaises(ValueError):frozen_rosters(b'invalid')
    def test_snapshot_and_missing_minutes_aggregate_only(self):
        def response(name):
            if name=='permissions':return perms()
            if name=='history_quota':return quota(True)
            if name=='subscription_quota':return quota()
            if name.startswith('snapshot'):return {'ret_code':0,'data':{'snapshot_list':[]}}
            return {'ret_code':0,'data':{'section_list':[],'volume_precision':0}}
        self.client.read=Mock(side_effect=response)
        r=collect(self.client,N,C,now=lambda:REFERENCE+timedelta(minutes=5))
        self.assertEqual(r['status'],'completed_diagnostic_only');self.assertEqual(r['attempted'],35);self.assertEqual(r['successful'],35)
        self.assertEqual(r['snapshots']['universe']['counts'],{'missing':500})
        self.assertEqual(r['snapshots']['cohort']['expected'],26)
        self.assertEqual(r['cohort']['reference_window']['labels']['open_label']['expected_minutes'],7150)
        self.assertEqual(r['cohort']['reference_window']['labels']['open_label']['valid_minutes'],0)
        self.assertEqual(r['cohort']['reference_window']['labels']['open_label']['complete_five_minute_blocks'],0)
        self.assertNotIn('_symbol_statuses',json.dumps(r));self.assertNotIn(N[0],json.dumps(r))
    def test_failed_batch_is_not_zero_or_complete(self):
        self.client.read=Mock(side_effect=[perms(),quota(True),quota(),RuntimeError('private')])
        r=collect(self.client,N,C,now=lambda:REFERENCE);self.assertEqual(r['status'],'stopped_on_error');self.assertEqual(r['attempted'],4)
        self.assertEqual(r['cohort']['reference_window']['labels']['close_label']['missing_unrequested_minutes'],7150)
        self.assertNotIn('private',json.dumps(r));self.assertFalse(r['admitted_for_execution'])

if __name__=='__main__':unittest.main()
