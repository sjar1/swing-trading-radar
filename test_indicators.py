import unittest
from intraday_turnover_replay import stocks_in_play, datetime, timedelta, NY

class OpeningTests(unittest.TestCase):
    def test_point_in_time(self):
        start = datetime(2026,12,15,9,30,tzinfo=NY)
        days = [start.date()-timedelta(days=i) for i in range(15,-1,-1)]
        rows = {'X':{d:dict(h=11,l=10,c=11,v=1000000) for d in days}}
        volumes = {d:{'X':100} for d in days}
        volumes[days[-1]]['X'] = 999999
        bars = {start+timedelta(minutes=i):dict(o=10,c=11,v=40) for i in range(6)}
        def run():
            return stocks_in_play(start, {'X':bars}, (days,rows,volumes))
        metrics, active, strict = run()
        self.assertEqual((metrics['X']['rvol'],metrics['X']['atr'],active,strict),
                         (2,1,['X'],['X']))
        bars[start+timedelta(minutes=4)]['c']=9
        self.assertEqual(run()[1:], (['X'],[]))
        del volumes[days[1]]
        self.assertEqual(run(), ({},[],[]))

    def test_breakout_need_only_cross_once(self):
        from intraday_turnover_replay import follow_through
        signal = dict(price=20, stop=19.8, strategy="opening_range_breakout")
        bars = [dict(c=20.1, l=20, v=100)]
        self.assertEqual(follow_through((30, signal), 31, bars)["price"], 20.1)
        self.assertEqual(signal["price"], 20)
        self.assertIsNone(follow_through((30, signal), 32, bars))
        for change in (dict(c=20), dict(l=19.7), dict(v=0), dict(c=21)):
            self.assertIsNone(follow_through((30, signal), 31, [dict(bars[0], **change)]))

    def test_noise_and_gap(self):
        from intraday_turnover_replay import above_noise
        bars = [dict(c=20, h=20.05, l=19.95) for _ in range(15)]
        self.assertFalse(above_noise(dict(price=20, stop=19.95), bars))
        self.assertTrue(above_noise(dict(price=20, stop=19.85), bars))
        bars[0] = dict(c=18)
        self.assertFalse(above_noise(dict(price=20, stop=19.85), bars))

    def test_confirmation_and_cache(self):
        from unittest.mock import patch
        import intraday_turnover_replay as r
        start = datetime(2026,12,15,9,30,tzinfo=NY)
        market = {'X':{start+timedelta(minutes=i):dict(t=(start+timedelta(minutes=i)).isoformat(),
                  o=10,l=9 if i==17 else 9.99,h=10.02,c=10.01 if i==16 else 10,v=100)
                  for i in (15,16,17)}}
        cache = {}
        def signal(rows, n):
            if len(rows)==1:
                return dict(price=10,stop=9.90,strategy='opening_range_breakout')
        with patch.object(r,'completed_session_bars',side_effect=lambda p,*a:(p['bars'],'usable')), patch.object(r,'pullback',side_effect=signal):
            r.simulate(start,market,True,cache=cache)
            result = r.simulate(start,market,True,confirm=True,cache=cache)
            self.assertEqual(result,r.simulate(start,market,True,confirm=True))
            self.assertEqual(result['entries'],1)
            self.assertEqual(result['trade_attribution'][0]['exit_reason'],'stop')

    def test_open_exit_precedes_later_extremes(self):
        from intraday_turnover_replay import exit_on_bar
        self.assertEqual(exit_on_bar(10,8,12,9,11,True,False),("time_limit",10))
        self.assertEqual(exit_on_bar(10,8,12,9,11,False,True),("session_flatten",10))
        self.assertEqual(exit_on_bar(8,8,12,9,11,True,False),("stop",8))
        self.assertEqual(exit_on_bar(12,8,12,9,11,True,False),("target",11))
        self.assertEqual(exit_on_bar(10,8,12,9,11,False,False),("stop",9))
