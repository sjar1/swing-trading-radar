import unittest
from bot2_peer_cohort_ceiling import ceiling
class Ceiling(unittest.TestCase):
    def test_ideal_cohort_cannot_repair_remainder(self):
        r=ceiling(500,26,181,24,375)
        self.assertEqual((r['potential_cohort_increment'],r['best_full_market_after_cohort'],r['additional_noncohort_required']),(2,183,193))
        self.assertTrue(r['impossible_after_perfect_cohort'])
    def test_target_exclusion(self):
        r=ceiling(500,26,374,24,375)
        self.assertFalse(r['impossible_after_perfect_cohort']);self.assertFalse(r['already_full'])
        self.assertTrue(ceiling(500,26,374,25,375)['impossible_after_perfect_cohort'])
    def test_reject_bad_margins(self):
        for args in [(500,26,10,20,375),(500,26,500,25,375),(500,26,180,27,375),(500,26,180,26,500)]:
            with self.assertRaises(ValueError):ceiling(*args)
    def test_exhaustive_small_disjoint_memberships(self):
        for c in range(1,6):
            for own in range(c+1):
                for outside in range(7-c+1):
                    r=ceiling(7,c,own+outside,own,5)
                    self.assertEqual(r['best_full_market_after_cohort'],outside+c)
                    self.assertEqual(r['additional_noncohort_required'],max(0,6-outside-c))
if __name__=='__main__':unittest.main()
