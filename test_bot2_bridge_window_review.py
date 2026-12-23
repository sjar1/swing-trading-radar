import copy
import unittest
from bot2_bridge_window_review import review

DAY='2026-12-22'
def report(day=DAY,n=200):
    book={'trades':[['ABC',n,10]],'costs_cents':{str(c):n-10*c for c in (0,1,2,3,5)},
          'counts':{'unknown':1,'no_fill':1},'signals':3}
    return {'session':day,'mode':'PAPER_DRY_RUN','feed':'iex','orders_submitted':0,'status':'closed',
            'through':day+'T15:59:00-05:00','bridge':{'status':'partial','through':day+'T15:40:00-05:00',
            'feeds':{'sip':{'quality':{'models':{'native':book}}}}}}

class Bridge(unittest.TestCase):
    def test_partial_matrices_not_closed_and_unknown(self):
        a=review([report()],[DAY],minutes_before_close=20)
        self.assertTrue(a['bridge_is_partial'])
        r=a['variants']['sip/quality/native']
        self.assertEqual(r['grid']['2'],180);self.assertEqual(r['unknown'],1)
        self.assertEqual(r['no_fill'],1);self.assertEqual(r['best_symbol']['without_best'],0)
        self.assertIsNone(a['variants']['iex/quality/native']['grid'])
    def test_two_days_and_concentration(self):
        a=review([report('2026-12-21',300),report(DAY,-100)],['2026-12-21',DAY],minutes_before_close=20)
        r=a['variants']['sip/quality/native'];self.assertEqual(r['grid']['2'],160)
        self.assertEqual(r['best_day']['without_best'],-120)
        self.assertEqual(r['unknown'],2)
    def test_different_cutoff_excluded(self):
        a=review([report()],[DAY],minutes_before_close=1)
        self.assertIsNone(a['variants']['sip/quality/native']['grid'])
        self.assertEqual(a['excluded'][DAY],'different bridge cutoff')
    def test_bad_grid_rejected(self):
        r=report();r['bridge']['feeds']['sip']['quality']['models']['native']['costs_cents']['2']+=1
        with self.assertRaises(ValueError):review([r],[DAY],minutes_before_close=20)
    def test_duplicate_conflict(self):
        a=report();b=copy.deepcopy(a);b['bridge']['feeds']={}
        with self.assertRaises(ValueError):review([a,b],[DAY],minutes_before_close=20)
    def test_order_rejected(self):
        a=report();a['orders_submitted']=1
        with self.assertRaises(ValueError):review([a],[DAY],minutes_before_close=20)
