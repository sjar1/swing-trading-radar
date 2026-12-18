import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import bot2_spread_study as s


class SpreadStudy(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)/'snapshot.json'
        self.day = dict(status='closed', through='2026-12-17T15:59:00-05:00',
                        rows=[], trials=[])
        self.data = dict(mode='PAPER_DRY_RUN', orders_submitted=0,
                         days={'17 SIP': self.day})

    def load(self):
        self.path.write_text(json.dumps(self.data))
        return s.read_days([self.path, self.path])

    def test_duplicate_and_bridge(self):
        self.assertEqual(s.report(self.load())['bridge']['sessions'], 1)
        self.assertNotIn('forward', s.report(self.load()))

    def test_no_orders(self):
        self.data['orders_submitted'] = 1
        with self.assertRaises(ValueError):
            self.load()

    def test_partial_and_iex(self):
        self.data['days']['17 IEX'] = self.day.copy()
        self.day['status'] = 'open'
        self.assertFalse(self.load())

    def test_date_mismatch(self):
        self.day['through'] = '2026-12-18'
        with self.assertRaises(ValueError):
            self.load()

    def test_selection_boundary(self):
        row = dict(symbol='ABC', ask=10.01, bid=10, signal='qualified')
        early = dict(rows=[row]*4, trials=[])
        late = dict(rows=[row]*10, trials=[])
        days = {s.CUT:early, '2026-09-17':late}
        self.assertFalse(s.select(days))
        early['trials'] = [dict(row, trial='retest')]
        self.assertEqual(s.select(days), {'ABC'})
        self.assertFalse(s.select(days, strict=True))
        early['rows'] = [row]*8+[dict(row, ask=10.02)]
        self.assertEqual(s.select(days), {'ABC'})

    def test_concentration(self):
        m = s.metrics([('1','A',100,10), ('2','A',20,5), ('2','B',-10,2)])
        self.assertEqual((m['stress'],m['without_day'],m['without_symbol']), (76,-4,-14))
