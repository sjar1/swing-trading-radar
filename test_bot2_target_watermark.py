import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import frozen,T,M,SYM
import bot2_target_watermark as w
import bot2_market_quote_clock as mq

S=timedelta(seconds=1)
def fixture():
    f=frozen();f['prior'].sort();d=w.plan(f)[0][0];return f,d
def bars(s,d,source='iex',mode='open',indices=range(25),delay=.5):
    rows=[]
    for j in indices:
        start=T+j*M;end=start+M;label=start if mode=='open' else end
        rows.append(dict(source=source,symbol=s,label=label,revision_at=end,
            received_at=end+delay*S,o=10,h=10.1,l=9.9,c=10,v=500,volume_unit='shares_per_minute'))
    return rows
class WatermarkTests(unittest.TestCase):
    def test_bar_at_exact_boundary_cannot_be_available(self):
        f,d=fixture();s=w.rank(f)[0];r=bars(s,d)
        a=w.review(f,r,d,d+6*S)
        b=a['observations']
        self.assertEqual(b['exact_0s']['single_source']['iex/open']['input_counts']['original_shape_inputs'],0)
        self.assertEqual(b['exact_2s']['single_source']['iex/open']['input_counts']['original_shape_inputs'],1)
        self.assertEqual(b['closed_minute_watermark']['single_source']['iex/open']['input_counts']['original_shape_inputs'],1)
        self.assertEqual(b['closed_minute_watermark']['feature_age_seconds'],60)
        self.assertEqual(a['watermark_net_input_count']['iex/open'],1)
        self.assertFalse(a['prior_RVOL_verified']);self.assertFalse(a['execution_admitted'])
    def test_delay_sensitivity_not_available(self):
        f,d=fixture();a=w.review(f,[],d,d+S)
        self.assertEqual(a['observations']['exact_2s']['status'],'cutoff_unavailable')
        self.assertEqual(a['observations']['exact_5s']['status'],'cutoff_unavailable')
    def test_mixed_source_gaps_never_merged(self):
        f,d=fixture();s=w.rank(f)[0]
        r=bars(s,d,indices=range(12))+bars(s,d,'moomoo_cur_kline','close',range(12,25))
        a=w.review(f,r,d,d+6*S)
        for key,v in a['observations']['closed_minute_watermark']['single_source'].items():
            self.assertEqual(v['input_counts']['original_shape_inputs'],0,key)
        self.assertFalse(a['price_or_volume_sources_combined'])
    def test_entire_alternate_lane_only(self):
        f,d=fixture();s=w.rank(f)[0];r=bars(s,d,indices=range(12))+bars(s,d,'moomoo_cur_kline','close')
        a=w.review(f,r,d,d+6*S)['observations']['closed_minute_watermark']
        self.assertEqual(a['matched_lanes']['moomoo_cur_kline/close']['moomoo_only'],1)
        self.assertEqual(a['matched_lanes']['moomoo_cur_kline/open']['moomoo_only'],0)
    def test_future_revision_not_retroactive(self):
        f,d=fixture();s=w.rank(f)[0];r=bars(s,d)
        bad=copy.copy(r[15]);bad.update(revision_at=d+S,received_at=d+2*S,o=None)
        a=w.review(f,r+[bad],d,d+6*S)
        self.assertEqual(a['observations']['closed_minute_watermark']['single_source']['iex/open']['input_counts']['original_shape_inputs'],1)
        self.assertEqual(a['observations']['exact_5s']['single_source']['iex/open']['input_counts']['original_shape_inputs'],0)
    def test_missing_volume_never_price_only_pass(self):
        f,d=fixture();s=w.rank(f)[0];r=bars(s,d);r[15]['volume_unit']='unknown'
        a=w.review(f,r,d,d+6*S)
        self.assertEqual(a['observations']['closed_minute_watermark']['single_source']['iex/open']['input_counts']['original_shape_inputs'],0)
    def test_foreign_roster_feed_and_decision_rejected(self):
        f,d=fixture()
        with self.assertRaises(ValueError):w.review(f,bars(SYM[-1],d),d,d+6*S)
        with self.assertRaises(ValueError):w.review(f,bars(w.rank(f)[0],d,'sip'),d,d+6*S)
        with self.assertRaises(ValueError):w.review(f,[],d+M,d+2*M)
    def test_quote_context_is_separate_and_not_later_reused(self):
        f,d=fixture();s=w.rank(f)[0];clock=mq.MarketQuoteClock(f)
        for b in clock.batches:
            if s in b:
                clock.record(d,b,dict(feed='iex',path=mq._path(b),requested_at=d-4*S,received_at=d-S,
                    quotes={s:dict(t=d-2*S,bp=10,ap=10.01,bs=1,**{'as':1})}))
        a=w.review(f,bars(s,d),d,d+6*S,quote_clock=clock)['observations']
        self.assertEqual(a['closed_minute_watermark']['single_source']['iex/open']['source_consistent_with_fresh_context_quote'],1)
        self.assertIsNone(a['exact_2s']['single_source']['iex/open']['source_consistent_with_fresh_context_quote'])
if __name__=='__main__':unittest.main()
