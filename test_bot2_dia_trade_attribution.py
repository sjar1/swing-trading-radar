import unittest
from datetime import datetime,timedelta,timezone
from bot2_dia_trade_attribution import *
D=datetime(2026,12,29,17,45,tzinfo=timezone.utc);T=D-M;A=D+21*M
def tr(sec,p,size=100,c=None,i=1,tape='B'):
    return dict(t=(T+timedelta(seconds=sec)).isoformat(),p=p,s=size,c=[' '] if c is None else c,z=tape,x='P',i=i)
def receipt(rows,token=None):
    return dict(symbol='DIA',feed='sip',start=T.isoformat(),end=D.isoformat(),
        requested_at=(D+20*M).isoformat(),received_at=(D+20*M+timedelta(seconds=1)).isoformat(),
        pages=[dict(request_page_token=None,payload=dict(symbol='DIA',trades=rows,next_page_token=token))])
def evaluate(rows,ref=(10,11,10,11,210),mm=(10,15,10,11,210),rec=None):
    return review(D,A,{T:rec or receipt(rows)},{T:ref},(D,D+timedelta(seconds=1),{D:mm}))['endpoints'][T.isoformat()]
class Attribution(unittest.TestCase):
    def test_strictest_condition(self):
        self.assertEqual(flags('B',[' ','I']),(False,True))
        self.assertEqual(flags('B',[' ','M']),(False,False))
        self.assertIsNone(flags('B',['?','I']))
        self.assertIsNone(flags('C',[' ']))
    def test_excluded_price_volume_and_counterfactual(self):
        r=evaluate([tr(1,10),tr(2,15,10,['I'],2),tr(3,11,i=3)])
        self.assertEqual(r['documented_vs_published_sip'],'ohlcv_agree')
        self.assertTrue(r['modes']['close_label']['permissive_rule_price_explanation_candidate'])
        self.assertFalse(r['modes']['open_label']['permissive_rule_price_explanation_candidate'])
    def test_unknown_condition_abstains(self):
        r=evaluate([tr(1,10,c=['?']),tr(2,11,i=2)])
        self.assertEqual(r['documented_rule_state'],'unknown_conditions')
        self.assertEqual(r['modes']['close_label']['moomoo_vs_permissive'],'unverified_reference')
    def test_odd_lot_no_bar(self):
        r=evaluate([tr(1,10,c=['I'])],ref=None)
        self.assertEqual(r['documented_rule_state'],'no_eligible_bar')
        self.assertFalse(r['exact_reference_reconstruction'])
    def test_truncated_abstains(self):
        r=evaluate([],rec=receipt([tr(1,10)],'next'))
        self.assertEqual(r['status'],'unavailable')
        self.assertEqual(r['trade_census']['status'],'truncated')
    def test_inclusive_api_endpoint_excluded(self):
        r=evaluate([tr(1,10),tr(3,11,i=2),tr(60,100,i=3)],ref=(10,11,10,11,200))
        self.assertTrue(r['exact_reference_reconstruction']);self.assertEqual(r['trade_census']['excluded_next_minute_trades'],1)
    def test_nanosecond_order_preserved(self):
        x=tr(1,10);y=tr(1,11,i=2);x['t']=T.strftime('%Y-%m-%dT%H:%M:')+'01.000000001Z';y['t']=x['t'].replace('001Z','002Z')
        self.assertEqual(evaluate([x,y],ref=(10,11,10,11,200))['documented_rule_state'],'complete_diagnostic')
        y['t']=x['t'];self.assertEqual(evaluate([x,y])['documented_rule_state'],'ambiguous_endpoint_order')
    def test_duplicate_and_future_rejected(self):
        with self.assertRaises(ValueError):evaluate([tr(1,10),tr(2,11)])
        r=receipt([tr(1,10)]);r['received_at']=(A+M).isoformat()
        with self.assertRaises(ValueError):evaluate([],rec=r)
    def test_reference_mismatch_prevents_attribution(self):
        r=evaluate([tr(1,10),tr(2,11,i=2)],ref=(10,11,10,11,300))
        self.assertEqual(r['documented_vs_published_sip'],'ohlc_only_agree');self.assertFalse(r['exact_reference_reconstruction'])
if __name__=='__main__':unittest.main()
