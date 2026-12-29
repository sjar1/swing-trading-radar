import copy,unittest
from bot2_moomoo_rest_cohort_review import assess,matched_morning_bounds,COHORT,SNAPSHOT,DAY,MORNING,M,BENCHMARKS
import test_bot2_moomoo_rest_cohort_pilot as fixtures
class ReviewTests(unittest.TestCase):
    def setUp(self):self.r,_=fixtures.CohortPilotTests().simulate()
    def test_complete_and_partial(self):
        self.assertEqual(assess(self.r),self.r)
        for kw in ({'used':1},{'fail':'round_2_DIA'},{'missing':'AAL','revise':'round_2_BB'}):
            r,_=fixtures.CohortPilotTests().simulate(**kw);self.assertEqual(assess(r),r)
    def test_tamper(self):
        for k,v in [('rest_max',63),('roster_sha256','bad'),('admitted_for_execution',True),('rest_successful',61)]:
            r=copy.deepcopy(self.r);r[k]=v
            with self.assertRaises(ValueError):assess(r)
        r=copy.deepcopy(self.r);r['windows']['elapsed']['modes']['open_label']['cohort']['stable']-=1
        with self.assertRaises(ValueError):assess(r)
        r=copy.deepcopy(self.r);r['label_age_counts']['round_1_cohort']['missing']=1
        with self.assertRaises(ValueError):assess(r)
    def test_morning(self):
        m=dict(session=DAY.isoformat(),snapshot_id=SNAPSHOT,through=(MORNING[1]-M).isoformat(),
               quality_cohort={'symbols':COHORT},feeds={f:{'quality':{'quality_cohort':{'expected_minutes':1430,'valid_minutes':1350},
               'proxy_minutes':{b:20 for b in BENCHMARKS}}} for f in ('iex','sip')})
        x=matched_morning_bounds(self.r,m)
        self.assertEqual(x['close_label']['iex']['cohort']['increment_min'],80)
        m['snapshot_id']='wrong'
        with self.assertRaises(ValueError):matched_morning_bounds(self.r,m)
if __name__=='__main__':unittest.main()
