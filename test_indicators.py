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
