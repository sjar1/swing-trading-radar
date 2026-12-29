import copy
import unittest
import test_bot2_moomoo_rest_benchmark_pilot as fixture
from bot2_moomoo_rest_benchmark_review import assess
class RestAuditTests(unittest.TestCase):
    def test_actual_shapes(self):
        t=fixture.TestRestBenchmark()
        for args in ({},{'used':34},{'after':2},{'fail':'round_2_DIA'},{'missing':'IWM','revise':True}):
            r,_=t.run_fake(**args);self.assertEqual(assess(r),r)
    def test_tampered_counts(self):
        r,_=fixture.TestRestBenchmark().run_fake()
        for field,value in [('subscriptions_created',1),('rest_attempted',11),('admitted_for_execution',True)]:
            x=copy.deepcopy(r);x[field]=value
            with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['windows']['morning_55']['modes']['close_label']['benchmarks']['DIA']['stable']=56
        with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['subscription_after']={'used':34}
        with self.assertRaises(ValueError):assess(x)
    def test_tampered_timing(self):
        r,_=fixture.TestRestBenchmark().run_fake()
        x=copy.deepcopy(r);x['rest_receipts'][5]['requested_at']=x['rest_receipts'][4]['received_at']
        with self.assertRaises(ValueError):assess(x)
if __name__=='__main__':unittest.main()
