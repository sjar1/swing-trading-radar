import unittest
from unittest.mock import Mock,patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bot2_moomoo_rest_cohort_pilot import *
from test_bot2_moomoo_rest_benchmark_pilot import Clock,quota,row,payload

class CohortPilotTests(unittest.TestCase):
    def simulate(self,used=0,after=0,fail=None,missing=None,revise=None,pace=1.3):
        c=Clock();calls=[]
        class R:
            def read(_,n):
                calls.append(n);c.sleep(pace)
                if n==fail:raise RuntimeError('PRIVATE')
                if n=='subscription_before':return quota(used)
                if n=='subscription_after':return quota(after)
                s=n.split('_')[-1];num=int((c.t-OPEN)/M)
                rows=[row(s,OPEN+i*M) for i in range(num+1)]
                if s==missing:rows=[]
                if n==revise:rows[10]['volume']=101
                return payload(rows)
        return collect(R(),clock=c.now,monotonic=c.mono,sleep=c.sleep),calls
    def test_exact_allowlist(self):
        r=CohortREST('a'*32,Ed25519PrivateKey.generate(),provider_quote_only_verified=True)
        self.assertEqual(len(r._requests),62);self.assertEqual(tuple(r._requests),NAMES)
        self.assertEqual(tuple(NAMES[1:5]),tuple('round_1_'+s for s in BENCHMARKS))
        self.assertTrue(all(p.method=='GET' and not p.body for p in r._requests.values()))
        for n in ('orders','history_quota','permissions','subscription'):
            with self.assertRaises(Exception):r.read(n)
    def test_digest_fail_closed(self):
        with patch('bot2_moomoo_rest_cohort_pilot.COHORT_HASH','a'*64):
            with self.assertRaises(ValueError):validate_roster()
    def test_complete(self):
        r,calls=self.simulate();self.assertEqual(tuple(calls),NAMES);self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['rest_attempted'],62);self.assertEqual(r['rest_successful'],62)
        self.assertEqual(r['subscription_before'],ZERO);self.assertEqual(r['subscription_after'],ZERO)
        for mode in ('open_label','close_label'):
            for window,n in [('morning_55',55),('stream_5',5),('elapsed',159),('ending_5',5),('ending_15',15),('ending_30',30)]:
                x=r['windows'][window]['modes'][mode]
                self.assertEqual(x['cohort']['stable'],26*n);self.assertEqual(x['benchmark' if 'benchmark' in x else 'benchmarks']['stable'],4*n)
                self.assertEqual(x['total']['complete_symbols'],30);self.assertEqual(x['total']['stable'],30*n)
        self.assertFalse(r['admitted_for_execution']);self.assertFalse(r['historical_raw_retained'])
        self.assertEqual(len(r['latest_candidate_label_age_seconds']),60)
        self.assertEqual(r['label_age_counts']['round_1_cohort']['expected'],26)
    def test_quota_gate(self):
        r,calls=self.simulate(used=1);self.assertEqual(calls,['subscription_before'])
        self.assertEqual(r['status'],'previous_quota_not_restored');self.assertNotIn('windows',r)
    def test_partial_failure(self):
        r,calls=self.simulate(fail='round_2_DIA');self.assertEqual(tuple(calls),NAMES[:32])
        self.assertEqual(r['status'],'stopped_or_unavailable');self.assertNotIn('PRIVATE',str(r))
        self.assertEqual(r['windows']['elapsed']['modes']['open_label']['cohort']['only_round1'],26*159)
    def test_missing_and_revision(self):
        r,_=self.simulate(missing='AAL',revise='round_2_BB',after=1)
        self.assertEqual(r['status'],'post_quota_unverified')
        x=r['windows']['morning_55']['modes']['open_label']
        self.assertEqual(x['cohort']['missing_both'],55);self.assertEqual(x['cohort']['revised'],1)
        self.assertEqual(x['cohort']['complete_symbols'],24)
    def test_wall_budget(self):
        r,calls=self.simulate(pace=14)
        self.assertLess(len(calls),62);self.assertEqual(r['status'],'stopped_or_unavailable')
    def test_outside_window(self):
        c=Clock(CLOSE-7*M);r=Mock()
        x=collect(r,clock=c.now,monotonic=c.mono,sleep=c.sleep)
        self.assertEqual(x['status'],'outside_authorized_window');r.read.assert_not_called()
if __name__=='__main__':unittest.main()
