import unittest,os
from unittest.mock import patch
import bot2_calendar_review as c
from bot2_monthly_review import winner
from test_bot2_expansion import T,M


class Archive(unittest.TestCase):
    def test_dates(self):
        days=c.regular()
        self.assertEqual(len(days),228)
        self.assertNotIn(c.SHORT,days)
        self.assertNotIn('2026-04-03',days)
        self.assertIn('2026-09-30',days)
        self.assertEqual(days,sorted(set(days)))

    def test_no_access(self):
        with patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'1'}),patch.object(c.s.f,'observe') as read:
            with self.assertRaises(ValueError):
                c.rebuild(T)
            read.assert_not_called()

    def test_rebuild(self):
        dates=[]
        def fake(start,now,feed,history,historical,past):
            self.assertEqual(feed,'sip')
            self.assertTrue(historical)
            self.assertEqual(len(past),len(dates))
            dates.append(start.date().isoformat())
            past.append(start)
            return dict(status='closed',through=(start+389*M).isoformat())
        with patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}),patch.object(c.s.f,'observe',fake):
            result=c.rebuild(T)
        self.assertEqual(dates,c.regular())
        self.assertEqual(result['orders_submitted'],0)

    def test_ranking(self):
        a=dict(score=100,completed=29,config='a')
        b=dict(score=-1,completed=30,config='b')
        self.assertEqual(winner([a,b]),b)
        with self.assertRaises(ValueError):
            winner([a])

    def test_full_split(self):
        import bot2_calendar_sensitivity as study
        dates=c.regular()+['2026-12-%02d'%i for i in c.s.f.CHECK]
        days={k:dict(rows=[],trials=[]) for k in dates}
        with patch('bot2_monthly_review.winner',return_value=dict(config=('immediate',0,False))):
            a=study.evaluate(days)
            self.assertEqual(a['prior_sessions'],177)
            self.assertEqual(a['available']['sessions'],63)
            days.pop('2026-12-03')
            with self.assertRaises(ValueError):
                study.evaluate(days)
