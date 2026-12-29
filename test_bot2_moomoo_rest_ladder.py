import unittest
import test_bot2_moomoo_rest_benchmark_pilot as fixture
from bot2_moomoo_rest_ladder import latency_receipt,capacity,prior_cohort_proposal
from bot2_ranked_data_challenger import digest
from bot2_moomoo_rest_benchmark_pilot import OPEN,CLOSE,DAY
class LadderTests(unittest.TestCase):
    def test_capacity_bounds(self):
        r=capacity({'median_seconds':1.5,'max_seconds':4.6})['rows']
        self.assertEqual(r['26']['two_round_requests_with_quota'],62)
        self.assertTrue(r['26']['below_local_pacing_capacity'])
        self.assertFalse(r['250']['below_local_pacing_capacity'])
        self.assertFalse(r['500']['below_entry_ip_ceiling'])
        self.assertFalse(r['500']['within_start_span_budget'])
    def test_completed_only(self):
        t=fixture.TestRestBenchmark();r,_=t.run_fake()
        self.assertEqual(latency_receipt(r)['request_count'],8)
        x,_=t.run_fake(used=34)
        with self.assertRaises(ValueError):latency_receipt(x)
    def test_prior_cohort_is_immutable(self):
        # Build 500 synthetic alphabetic tickers; fixture not a live roster.
        names=tuple('Z'+chr(65+i//26)+chr(65+i%26) for i in range(500))
        p=dict(version='ranked_data_ladder_v1',session=DAY.isoformat(),ranked=names,
            eligible=names[:465],ranked_sha256=digest(names),eligible_sha256=digest(names[:465]),
            selection_published=(OPEN-fixture.M).isoformat(),opening=OPEN.isoformat(),closing=CLOSE.isoformat(),
            original_cohort=names[:26],snapshot_id='synthetic')
        r,_=fixture.TestRestBenchmark().run_fake()
        q=prior_cohort_proposal(p,r)
        self.assertEqual(q['original_cohort_sha256'],digest(names[:26]))
        self.assertEqual(q['rest_max'],62);self.assertEqual(q['subscriptions'],0)
        self.assertFalse(q['admitted_for_execution'])
        p['original_cohort']=names[:25]
        with self.assertRaises(ValueError):prior_cohort_proposal(p,r)
if __name__=='__main__':unittest.main()
