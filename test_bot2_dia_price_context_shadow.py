import copy
import unittest
from datetime import datetime,timedelta
from bot2_dia_price_context_shadow import review_decision,retrospective_capacity,M,S
D=datetime.fromisoformat('2026-12-29T10:00:00-05:00')
A=D+21*M

def receipt(source='tiingo', mode='open', p=(100,101), volume=0):
    shift=M if mode=='close' else 0*M
    t=(D-16*M+shift,D-M+shift)
    req=D+20*M if source=='sip' else D
    return dict(source=source,symbol='DIA',requested_at=req,received_at=req+S,
        rows={k:dict(o=v,h=v,l=v,c=v,v=volume) for k,v in zip(t,p)})

def review(i=None,t=None,r=None,other=2):
    return review_decision(D,i,t,r,A,other)['labels']['open']

class Tests(unittest.TestCase):
    def test_zero_volume_price_pair_only(self):
        a=review(t=receipt(),r=receipt('sip',volume=100))
        self.assertTrue(a['new_direction']);self.assertEqual(a['new_direction_reference'],'agree')
        self.assertTrue(a['benchmark_vote_only']['3']['challenger'])
        self.assertIsNone(a['benchmark_vote_only']['3']['control'])
    def test_false_bullish_count(self):
        a=review(t=receipt(),r=receipt('sip',p=(101,100),volume=100))
        self.assertTrue(a['benchmark_vote_only']['3']['new_false_pass'])
    def test_unknown_reference(self):
        self.assertTrue(review(t=receipt())['benchmark_vote_only']['3']['new_pass_unknown_reference'])
    def test_late_minute(self):
        t=receipt();t['received_at']=D+5*S
        self.assertFalse(review(t=t)['new_direction'])
    def test_incomplete_before_close(self):
        t=receipt();t['requested_at']=D-S
        self.assertFalse(review(t=t)['new_direction'])
    def test_no_mixed_source_endpoints(self):
        i=receipt('iex',volume=100);t=receipt();i['rows'].pop(D-M);t['rows'].pop(D-16*M)
        self.assertFalse(review(i,t)['new_direction'])
    def test_conflict(self):
        i=receipt('iex',p=(101,102),volume=100);i['rows'].pop(D-M)
        a=review(i,receipt())
        self.assertTrue(a['overlap_conflict']);self.assertFalse(a['new_direction'])
    def test_never_override_control(self):
        a=review(receipt('iex',p=(101,100),volume=100),receipt())
        self.assertFalse(a['new_direction']);self.assertFalse(a['benchmark_vote_only']['3']['challenger'])
    def test_missing_or_negative_volume_rejected(self):
        for v in (None,-1,True,float('nan')):
            with self.subTest(v=v):
                self.assertFalse(review(t=receipt(volume=v))['new_direction'])
    def test_invalid_price_rejected(self):
        self.assertFalse(review(t=receipt(p=(0,101)))['new_direction'])
    def test_label_hypotheses_not_pooled(self):
        a=review_decision(D,None,receipt(mode='close'),None,A,3)['labels']
        self.assertFalse(a['open']['new_direction']);self.assertTrue(a['close']['new_direction'])
    def test_no_reference_until_mature(self):
        a=review_decision(D,None,receipt(),receipt('sip',volume=100),D+19*M,2)['labels']['open']
        self.assertEqual(a['new_direction_reference'],'unknown')
    def test_capacity_receipt(self):
        w={'date':'2026-12-29','open':D-30*M,'close':D+360*M,'entry_start':D-15*M,'entry_end':D+315*M}
        f={'window':w,'frozen_at':D-60*M}
        b={'expected_completed':334,'valid_ohlc':334,'valid_positive_volume_ohlcv':147,'missing_prices_or_bars':0,'missing_or_nonpositive_volume':187}
        r=dict(schema=3,provider='Tiingo',status='completed_diagnostic',protected_market_data_verified=True,raw_data_retained=False,orders_submitted=0,execution_eligible=False,session_date=w['date'],completed_bar_anchor=D+304*M,bars={'DIA':{'hypotheses':{'start_label':b,'end_label':b}}})
        a=retrospective_capacity(r,f)
        self.assertEqual(a['entry_boundaries'],62)
        self.assertEqual(a['label_hypotheses']['start_label']['fully_covered_retrospective_dia_pairs'],62)
        self.assertIsNone(a['label_hypotheses']['start_label']['exact_live_asof_dia_pairs'])
        r=copy.deepcopy(r);r['bars']['DIA']['hypotheses']['end_label']['valid_ohlc']=333
        with self.assertRaises(ValueError):retrospective_capacity(r,f)
    def test_never_execution_admission(self):
        a=review_decision(D,None,receipt(),None,A)
        self.assertFalse(a['execution_admitted']);self.assertFalse(a['price_finality_verified']);self.assertEqual(a['orders_submitted'],0)

if __name__=='__main__':unittest.main()
