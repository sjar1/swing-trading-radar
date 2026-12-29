import unittest
from bot2_quote_latency_replay import model,PLANS

class LatencyTests(unittest.TestCase):
    def test_fixed_wave_beats_serial(self):
        a=model([.8]*6,PLANS['serial']);b=model([.8]*6,PLANS['approved_three_two_one'])
        self.assertAlmostEqual(a['ideal_elapsed_seconds'],4.8)
        self.assertAlmostEqual(b['ideal_elapsed_seconds'],2.4)
        self.assertFalse(a['all_before_fixed_cutoff']);self.assertTrue(b['all_before_fixed_cutoff'])
        self.assertEqual(b['modeled_names_received_before_cutoff'],504)
    def test_exact_cutoff_not_eligible(self):
        r=model([1,1,1,1,1,2],PLANS['approved_three_two_one'])
        self.assertFalse(r['all_before_fixed_cutoff'])
        self.assertEqual(r['modeled_names_received_before_cutoff'],474)
    def test_reject_invalid_membership(self):
        for w in [((0,1,2,3),(4,),(5,)),((0,1,2),(3,),(3,),(5,)),((0,1,2),(3,4,5),)]:
            with self.assertRaises(ValueError):model([1]*6,w)
    def test_reject_nonfinite(self):
        for v in (float('nan'),-1,True):
            with self.assertRaises(ValueError):model([v]*6,PLANS['serial'])
