import unittest
from datetime import timedelta
from bot2_moomoo_asof_adapter import rt_observations,kline_observations
from test_bot2_crossfeed_asof import O,C,D,A,run,entry,M

def ms(t):return int(t.timestamp()*1000)

def point(t,volume=1234):
    return dict(time=ms(t),open=10,high=11,low=9,cur_price=10.5,volume=volume)

def rt(points,precision=2,section='US_REGULAR',symbol='US.AAA'):
    return dict(ret_code=0,data=dict(volume_precision=precision,section_list=[
        dict(code=symbol,trade_section=section,point_list=points)]))

def frame(t,sent,volume=12):
    return dict(type='KLINE',symbol='US.AAA',timestamp=ms(sent),
        data=dict(period='1m',adjust='none',kl_list=[dict(time_ms=ms(t),open_price=10,
            high_price=11,low_price=9,close_price=10.5,volume=volume)]))

class AdapterTests(unittest.TestCase):
    def test_rt_scaling_and_send_receive_separation(self):
        x=rt_observations(rt([point(O+M)]),'AAA',O,C,D,D+timedelta(seconds=1))[0]
        self.assertEqual((x['v'],x['revision_at'],x['received_at']),(12.34,D,D+timedelta(seconds=1)))
        self.assertEqual(x['volume_unit'],'shares_per_minute')
        self.assertEqual(entry(run([x]),'moomoo_rt/close')['input_opportunities']['minute_price_count'],0)

    def test_rest_started_before_close_cannot_attest_post_close(self):
        x=rt_observations(rt([point(O)]),'AAA',O,C,O+M-timedelta(seconds=1),O+M+timedelta(seconds=1))[0]
        self.assertEqual(entry(run([x]),'moomoo_rt/open')['minute_status']['no_post_close_revision'],1)

    def test_duplicate_and_missing_volume_are_not_filled(self):
        x=rt_observations(rt([point(O),point(O),point(O+M,0)]),'AAA',O,C,D-M,D-M+timedelta(seconds=1))
        result=entry(run(x),'moomoo_rt/open')
        self.assertEqual(result['minute_status']['invalid_latest_price'],1)
        self.assertEqual(result['minute_status']['price_only'],1)
        self.assertIsNone(rt_observations(rt([point(O)],None),'AAA',O,C,D,D)[0]['v'])

    def test_extended_and_bad_scope(self):
        self.assertEqual(rt_observations(rt([point(O-M)],section='US_PREMARKET'),'AAA',O,C,D,D),[])
        for payload in (rt([point(O)],symbol='US.BBB'),rt([point(O-M)]),
            {'ret_code':-9},rt([point(O+timedelta(seconds=1))])):
            with self.assertRaises(ValueError):rt_observations(payload,'AAA',O,C,D,D)

    def test_push_and_rt_same_values_distinct_clock(self):
        x=kline_observations(frame(O,O+M),'AAA',O,C,O+M+timedelta(seconds=1))
        y=rt_observations(rt([point(O+M,1200)]),'AAA',O,C,D,D+timedelta(seconds=1))
        d=run(x+y)['retrospective_matches']['moomoo_rt/close__moomoo_kline/open']['quality']
        self.assertEqual(d['ohlc_agree'],1)
        self.assertEqual(d['normalized_volume_comparison']['normalized_volume_equal'],1)

    def test_push_invalid_volume_and_dimension(self):
        x=kline_observations(frame(O,O+M,1.5),'AAA',O,C,O+2*M)[0]
        self.assertIsNone(x['v'])
        f=frame(O,O+M);f['data']['adjust']='forward_exclude_dividend'
        with self.assertRaises(ValueError):kline_observations(f,'AAA',O,C,O+2*M)
        with self.assertRaises(ValueError):kline_observations(frame(O,O+M),'AAA',O,C,O)

if __name__=='__main__':unittest.main()
