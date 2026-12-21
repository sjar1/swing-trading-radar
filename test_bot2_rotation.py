import unittest
from unittest.mock import patch
from test_bot2_expansion import T,M
import bot2_bridge as b
import bot2_rotation as r


def quote(ms,ask=10):
    return dict(t=(T+b.timedelta(milliseconds=ms)).isoformat(),bp=9.99,ap=ask,bs=1,**{'as':1})


class Window(unittest.TestCase):
    def test_first_valid(self):
        pre=quote(-100)
        later=quote(2000)
        self.assertEqual(b.split_window([pre,quote(5,9),later],T),(pre,None,'later_valid_update',later))

    def test_no_cherry_picking(self):
        first=quote(1,11)
        _,post,_,alt=b.split_window([quote(-1),first,quote(50)],T)
        self.assertEqual(post,first)
        self.assertEqual(alt,first)

    def test_boundary(self):
        for rows,label in [([quote(-1),quote(0),quote(2001)],'no_update'),
                           ([quote(-1),quote(2,9)],'invalid_updates'),
                           ([quote(5),quote(-1)],'unordered'),
                           ([quote(-5001),quote(100)],'no_valid_prior')]:
            self.assertEqual(b.split_window(rows,T)[2:],(label,None))

    def test_truncated(self):
        with patch.object(b.x.r,'historical_get',return_value=dict(next_page_token='more')) as get:
            self.assertEqual(b.quote_window('ABC',T,'iex')[2: ],('truncated',None))
            get.assert_called_once()


class Rotation(unittest.TestCase):
    def setUp(self):
        self.c=dict(signal='qualified',trial='higher_low',decision=T.isoformat(),symbol='A',
                    market=dict(as_of=(T-M).isoformat(),returns=dict(IWM=.01,SPY=.02)))
        self.wait=dict(self.c,trial='retest',origin=T.isoformat(),decision=(T+M).isoformat())
        self.day=dict(rows=[],trials=[self.c,self.wait])

    def test_no_double_entry(self):
        self.assertEqual(r.choose(self.day,'lead_else_wait',0,None)['trials'],[self.wait])
        self.assertEqual(r.choose(self.day,'lag_else_wait',0,None)['trials'],[self.c])

    def test_no_fallback(self):
        self.day['trials'].pop()
        self.assertFalse(r.choose(self.day,'lead_else_wait',0,None)['trials'])

    def test_future(self):
        self.c['market']['as_of']=T.isoformat()
        with self.assertRaises(ValueError):
            r.choose(self.day,'immediate',0,None)

    def test_cap(self):
        self.c['cap_10']=dict(exit_minute=(T+10*M).isoformat(),net=-1)
        self.assertEqual(r.choose(self.day,'lag',10,None)['trials'][0]['net'],-1)
        self.assertNotIn('net',self.c)
        self.c['cap_10']['exit_minute']=T.isoformat()
        with self.assertRaises(ValueError):
            r.choose(self.day,'lag',10,None)

    def test_stressed_drawdown(self):
        a=r.daily_risk([('D2','X',-10,5),('D1','X',20,5),('D2','Z',6,1),('D3','Y',-2,1)])
        self.assertEqual(a,dict(active_days=3,positive_days=1,symbols=3,stressed_close_drawdown=20))
