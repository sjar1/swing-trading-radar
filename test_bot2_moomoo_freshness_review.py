import unittest,copy
from bot2_moomoo_freshness_review import assess
import test_bot2_moomoo_freshness_pilot as fixture
class FreshnessAuditTests(unittest.TestCase):
    def test_complete(self):
        r,_=fixture.FreshnessTests().simulate();self.assertEqual(assess(r),r)
    def test_partial(self):
        for kw in ({'used':1},{'fail':'quote_1'},{'revise':True,'late':True},{'after':1}):
            r,_=fixture.FreshnessTests().simulate(**kw);self.assertEqual(assess(r),r)
    def test_tamper(self):
        r,_=fixture.FreshnessTests().simulate()
        for k,v in [('moomoo_attempted',63),('admitted_for_execution',True),('roster_sha256','wrong')]:
            x=copy.deepcopy(r);x[k]=v
            with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['results']['close_label']['symbols']['DIA']['delays']['0']['candidate_available']=True
        with self.assertRaises(ValueError):assess(x)
        x=copy.deepcopy(r);x['results']['close_label']['groups']['cohort']['delays']['5']['candidate_available']+=1
        with self.assertRaises(ValueError):assess(x)
if __name__=='__main__':unittest.main()
