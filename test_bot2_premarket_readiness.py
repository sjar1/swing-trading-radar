"""Timing-only tests for future early data checks, no launch."""
import unittest
from test_bot2_rolling_top50_review import frozen
from test_bot2_rolling_top50 import O, M, PUB, PRIOR
from bot2_premarket_readiness import plan

class EarlyReadiness(unittest.TestCase):
    def test_early_capture_timing_and_maturity(self):
        r=plan(frozen(),PUB,PRIOR);c={x['checkpoint']:x for x in r['checkpoints']}
        self.assertEqual(c['proposed_preopen']['due_anchors'],0)
        self.assertEqual(c['proposed_opening']['due_decisions'],0)
        self.assertEqual(c['proposed_opening']['due_anchors'],2)
        self.assertEqual(c['proposed_first_comprehensive']['due_decisions'],3)
        self.assertEqual(c['proposed_first_comprehensive']['mature_reference_opportunities'],0)
        self.assertEqual(c['existing_morning']['due_decisions'],7)
        self.assertEqual(c['existing_morning']['mature_reference_opportunities'],3)
        self.assertFalse(any(x['actual_live_receipts_verified'] for x in c.values()))
        self.assertFalse(r['workflow_changed'])
    def test_late_published_frozen_metadata_not_available_premarket(self):
        s=frozen();s['frozen_at']=(O-10*M).isoformat()
        r=plan(s,O-9*M,PRIOR)
        self.assertFalse(r['checkpoints'][0]['frozen_available'])
        self.assertTrue(r['checkpoints'][1]['frozen_available'])
    def test_same_regular_calendar_and_no_after_open_publication(self):
        for p,dates in ((O,PRIOR),(PUB,PRIOR[::-1])):
            with self.assertRaises(ValueError):plan(frozen(),p,dates)
        s=frozen();s['window']['close']=(O+210*M).isoformat()
        with self.assertRaises(ValueError):plan(s,PUB,PRIOR)
