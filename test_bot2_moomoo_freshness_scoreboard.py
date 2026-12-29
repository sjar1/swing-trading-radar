import unittest
import test_bot2_moomoo_freshness_pilot as f
from bot2_moomoo_freshness_scoreboard import summarize
class ScoreboardTests(unittest.TestCase):
    def test_candidate_separate_from_later_confirmation(self):
        r,_=f.FreshnessTests().simulate()
        x=summarize(r);v=x['modes']['close_label']['2']['groups']['benchmarks']
        self.assertEqual(v['candidate'],1);self.assertEqual(v['old_candidate'],0)
        self.assertEqual(v['stable_newest_increment'],1);self.assertFalse(x['admitted_for_execution'])
        self.assertFalse(x['modes']['close_label']['2']['all_benchmarks_stable_quote'])
    def test_revised_and_stale_not_promoted(self):
        r,_=f.FreshnessTests().simulate(revise=True,late=True)
        v=summarize(r)['modes']['close_label']['2']['groups']['benchmarks']
        self.assertEqual(v['candidate'],1);self.assertEqual(v['stable'],0);self.assertEqual(v['joint_quote'],0)
    def test_no_receipt(self):
        r,_=f.FreshnessTests().simulate(used=1);x=summarize(r)
        self.assertNotIn('modes',x);self.assertFalse(x['admitted_for_execution'])
if __name__=='__main__':unittest.main()
