import unittest
import bot2_close_review as c
from test_bot2_audit import sample
from test_bot2_expansion import W,T,M


class Close(unittest.TestCase):
    def test_prior_window(self):
        self.assertFalse(c.eligible(W,T+4*M))
        self.assertTrue(c.eligible(W,T+5*M))
        self.assertFalse(c.eligible(W,T+410*M))
        self.assertTrue(c.eligible(W,T+411*M))
        self.assertFalse(c.eligible(W,T+1440*M))

    def test_summary(self):
        r=sample()
        import bot2_audit
        bot2_audit.audit(r)
        a=c.review(r)
        self.assertFalse(a['paired_close'])
        self.assertEqual(a['portfolios']['core/reference']['without_best'],0)
        self.assertEqual(len(a['portfolios']),80)

    def test_stress(self):
        trades=[('Q',200,10),('Q',100,10),('W',-100,20)]
        costs={str(i):200-i*40 for i in [0,1,2,3,5]}
        m=c.metrics(trades,costs,1)
        self.assertEqual(m['without_best'],-140)
        costs['2']=0
        with self.assertRaises(ValueError):
            c.metrics(trades,costs,1)

    def test_paired_exit_audit(self):
        r=sample()
        import bot2_audit
        bot2_audit.audit(r)
        book=dict(trades=[["X",100,5]],costs_cents={str(i):100-i*5 for i in (0,1,2,3,5)},
                  matched_minute_trades=[],matched_minute_counts={'unknown':1},
                  minute_outcomes={'missing_bar':1},coarse_outcomes={'target':1},paired_attempts=1)
        r['bridge']=dict(feeds=dict(iex={k:dict(models=dict(five_minute_exit=book))
                                       for k in ('original','quality')}))
        a=c.review(r)
        self.assertEqual(a['exit_checks']['iex/quality/five_minute_exit']['stress_change'],90)
        self.assertFalse(a['paired_close'])
        book['paired_attempts']=2
        with self.assertRaises(ValueError):
            c.review(r)
