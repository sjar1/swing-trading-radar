import unittest
from datetime import timedelta
from bot2_third_source_tick_review import audit
from test_bot2_benchmark_gap_fusion import row,A
from test_bot2_crossfeed_asof import O,C,D,M

def tick(i,p=10,delay=1,at=None,sym='DIA',v=1):
    event=O+i*M+timedelta(seconds=59)
    return dict(received_at=at if at is not None else event+timedelta(seconds=delay),
                payload={'type':'trade','data':[dict(s=sym,p=p,t=int(event.timestamp()*1000),v=v,c=['x'])]})

def run(messages,records=(),spans=None,a=A,lag='2'):
    out=audit(messages,spans if spans is not None else [(O,D+M)],records,O,C,a,[D])
    return out,out['decisions'][0]['delays'][lag]['symbols']['DIA']

class ThirdSourceTickTests(unittest.TestCase):
    def test_pair_tick_support_is_not_bar_recovery(self):
        t=[tick(9),tick(24,11)]
        r=[row('sip',9),row('sip',24,price=11)]
        a,v=run(t,r)
        self.assertTrue(v['reported_tick_pair'])
        self.assertFalse(v['iex_pair'])
        self.assertEqual(v['delayed_reference_direction_comparison'],'agree')
        self.assertFalse(a['bar_coverage_verified'])
        self.assertFalse(a['price_updating_conditions_verified'])
        self.assertFalse(a['venue_coverage_verified'])
        self.assertFalse(a['live_execution_admitted'])

    def test_no_cross_disconnect_or_late_packet(self):
        t=[tick(9),tick(24,11)]
        _,v=run(t,spans=[(O,O+15*M),(O+16*M,D+M)])
        self.assertEqual(v['endpoint_status'],['transport_gap','reported_tick_only'])
        self.assertFalse(v['reported_tick_pair'])
        _,v=run(t,lag='0')
        self.assertFalse(v['reported_tick_pair'])

    def test_stale_future_unverified_size_and_ambiguous_update(self):
        t=[tick(9),tick(24,11),tick(24,12)]
        _,v=run(t)
        self.assertEqual(v['endpoint_status'][-1],'ambiguous_latest_trade')
        _,v=run([tick(9),tick(24,11,v=0)])
        self.assertEqual(v['endpoint_status'][-1],'no_reported_trade')
        with self.assertRaises(ValueError):run([tick(9,delay=-1)])
        with self.assertRaises(ValueError):run([tick(9,sym='AAPL')])

    def test_delayed_reference_cannot_be_live(self):
        a=D+timedelta(seconds=10)
        r=[row('sip',9),row('sip',24,price=11)]
        _,v=run([tick(9),tick(24,11)],r,[(O,a)],a=a)
        self.assertTrue(v['reported_tick_pair'])
        self.assertFalse(v['delayed_reference_mature'])
        self.assertEqual(v['delayed_reference_direction_comparison'],'unknown')

    def test_receipt_order_and_no_reference_fabrication(self):
        with self.assertRaises(ValueError):run([tick(24),tick(9)])
        _,v=run([tick(9),tick(24,11)])
        self.assertEqual(v['delayed_reference_direction_comparison'],'unknown')
        self.assertTrue(v['reported_tick_pair'])

if __name__=='__main__':unittest.main()
