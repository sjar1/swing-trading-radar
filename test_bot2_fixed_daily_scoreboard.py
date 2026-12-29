import unittest,json
from pathlib import Path
from bot2_fixed_daily_scoreboard import scoreboard,_row

class DailyBoard(unittest.TestCase):
    def setUp(self):
        self.m=json.loads(Path('bot2_profit_holdout_v1.json').read_text())
    def test_empty_unavailable(self):
        v=scoreboard([],self.m,'2026-12-29')
        self.assertEqual(v['session_status'],'unavailable')
        self.assertEqual(len(v['daily']),24)
        self.assertTrue(all(r['completed'] is None for r in v['daily'].values()))
        self.assertEqual(len(v['missing_due_sessions']),3)
        self.assertEqual(len(v['future_registered_sessions']),17)
    def test_short_session_excluded(self):
        with self.assertRaises(ValueError):scoreboard([],self.m,'2026-12-24')
    def test_future_session_rejected(self):
        with self.assertRaises(ValueError):scoreboard([{'report':{'session':'2026-12-30'}}],self.m,'2026-12-29')
    def test_duplicate_conflict(self):
        with self.assertRaises(ValueError):scoreboard([{'report':{'session':'2026-12-29'},'id':1},{'report':{'session':'2026-12-29'},'id':2}],self.m,'2026-12-29')
