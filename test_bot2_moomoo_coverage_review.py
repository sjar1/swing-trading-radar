import copy
import unittest
from datetime import timedelta
from unittest.mock import Mock
from bot2_moomoo_coverage_review import complement_bounds,review
from bot2_moomoo_pilot_run import REFERENCE,collect
from test_bot2_moomoo_pilot_run import responses
from bot2_moomoo_readonly import BENCHMARKS

class CoverageReview(unittest.TestCase):
    def test_sharp_bounds(self):
        self.assertEqual(complement_bounds(275,70,274),dict(new_min=204,new_max=205,union_min=274,union_max=275,overlap_min=69,overlap_max=70))
        self.assertEqual(complement_bounds(10,0,10)['new_min'],10)
        self.assertEqual(complement_bounds(10,10,4)['new_max'],0)
    def test_invalid_counts_fail_closed(self):
        for args in [(275,276,1),(2,-1,2),(2,False,1),(2,1.0,1),(-1,0,0)]:
            with self.subTest(args=args),self.assertRaises(ValueError):complement_bounds(*args)
    def pair(self):
        c=Mock();c.read.side_effect=responses
        p=collect(c,now=lambda:REFERENCE+timedelta(minutes=15))
        r={'mode':'PAPER_DRY_RUN','orders_submitted':0,'status':'partial','session':p['session'],'through':(REFERENCE-timedelta(minutes=1)).isoformat(),'captured_at':REFERENCE.isoformat(),'feeds':{k:{'quality':{'proxy_minutes':{s:1 for s in BENCHMARKS}}} for k in ('iex','sip')}}
        return p,r
    def test_empty_is_not_profit_or_executable(self):
        p,r=self.pair();v=review(p,r);self.assertEqual(v['totals']['open_label']['moomoo'],0);self.assertEqual(v['totals']['open_label']['new_max'],0);self.assertFalse(v['executable'])
    def test_tampered_reference_or_partial_request_rejected(self):
        p,r=self.pair();r['through']=REFERENCE.isoformat()
        with self.assertRaises(ValueError):review(p,r)
        p,r=self.pair();p['successful'].pop()
        with self.assertRaises(ValueError):review(p,r)
        p,r=self.pair();p['minute']['DIA']['retrospective_reference_window']['close_label']['counts']['missing']=274
        with self.assertRaises(ValueError):review(p,r)
    def test_current_release_does_not_become_asof(self):
        p,r=self.pair();r['captured_at']=(REFERENCE+timedelta(minutes=20)).isoformat()
        with self.assertRaises(ValueError):review(p,r)

if __name__=='__main__':unittest.main()
