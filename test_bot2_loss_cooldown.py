import unittest
from unittest.mock import patch
import bot2_loss_cooldown as c

class Cooldown(unittest.TestCase):
    def test_prior_only_and_size(self):
        def day(net):
            return {'rows':[dict(signal='qualified',bid=10,ask=10,entry=10,stop=9,
                                 cost=0,qty=10,symbol='ABC',net=net)],'trials':[]}
        def portfolio(pool, patterns, unresolved):
            return {'closed':pool['rows'],'counts':{}}
        with patch.object(c.x,'execution_ok',return_value=True), patch.object(c.study.f,'portfolio',side_effect=portfolio):
            _, trades, state=c.replay({'2026-01-02':day(-1),'2026-01-05':day(2)},(1,.5))
            self.assertEqual([t[3] for t in trades],[10,5])
            self.assertEqual([t[2] for t in trades],[-100,100])
            self.assertEqual(state[0][1],{'ABC'})
            self.assertEqual(state[1][1],set())
            _, next_trades,_=c.replay({'2026-01-06':day(1)},(1,.5),state)
            self.assertEqual(next_trades[0][3],10)
            with self.assertRaises(ValueError):
                c.replay({'2026-01-05':day(1)},(1,.5),state)

if __name__=='__main__':
    unittest.main()
