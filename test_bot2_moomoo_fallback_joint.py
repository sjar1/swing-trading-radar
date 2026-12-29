import unittest
import test_bot2_moomoo_freshness_pilot as f
from bot2_moomoo_fallback_joint import review
class JointTests(unittest.TestCase):
    def test_two_second_increment_and_union_identity(self):
        r,_=f.FreshnessTests().simulate()
        z=review(r)
        b=z['modes']['close_label']['2']['groups']['benchmarks']
        self.assertEqual(b['alternate_only_bar'],1)
        self.assertEqual(b['alternate_only_bar_and_fresh_quote'],0)
        self.assertEqual(b['retrospectively_confirmed_increment'],0)
        later=z['modes']['close_label']['5']['groups']['benchmarks']
        self.assertEqual(later['alternate_only_bar_and_fresh_quote'],3)
        self.assertEqual(later['retrospectively_confirmed_increment'],3)
        self.assertFalse(z['execution_admitted'])
        for m in z['modes'].values():
            for a in m.values():
                for x in a['groups'].values():
                    self.assertEqual(x['potential_union_bars']+x['neither_bar'],x['expected'])
    def test_revised_stale_not_an_increment(self):
        r,_=f.FreshnessTests().simulate(revise=True,late=True)
        b=review(r)['modes']['close_label']['2']['groups']['benchmarks']
        self.assertEqual(b['alternate_only_bar_and_fresh_quote'],0)
        self.assertEqual(b['retrospectively_confirmed_increment'],0)
    def test_missing_receipt_not_success(self):
        r,_=f.FreshnessTests().simulate(used=1);z=review(r)
        self.assertEqual(z['modes'],{});self.assertFalse(z['execution_admitted'])
if __name__=='__main__':unittest.main()
