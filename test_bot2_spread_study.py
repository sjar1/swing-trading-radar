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


    def test_telemetry_only_change(self):
        self.day.update(coverage_check={'absent':['DV']}, shared_cutoff='now', shared_usable=[])
        rebuilt = dict(self.data, days={'2026-12-17 SIP':dict(
            status='closed', through=self.day['through'], rows=[], trials=[])})
        self.assertEqual(len(s.closed_sessions([self.data, rebuilt])), 1)
        rebuilt['days']['2026-12-17 SIP']['rows'].append(dict(signal='missing_market'))
        with self.assertRaises(ValueError):
            s.closed_sessions([self.data, rebuilt])

    def test_outcome_revision_fails(self):
        self.day['rows'] = [dict(net=1)]
        revised = dict(self.data, days={'17 SIP':dict(self.day, rows=[dict(net=-1)])})
        with self.assertRaises(ValueError):
            s.closed_sessions([self.data, revised])

    def test_no_evidence_before_cutoff(self):
        self.assertEqual(s.forward_summary(self.data), [])
        self.data['days']['18 SIP'] = dict(self.day, status='partial')
        self.assertEqual(s.forward_summary(self.data), [])

    def test_forward_rejections(self):
        self.data['days']['18 SIP'] = dict(self.day, through='2026-12-18',
            trials=[dict(symbol='AI', signal='market_filter'),
                    dict(symbol='HIMS', signal='payoff_filter', net=-3.60)])
        lines = s.forward_summary(self.data)
        self.assertIn('Frozen stocks · market filter 1', lines)
        self.assertIn('| historical | 0 | 0 | 0 | — | — |', lines)
        self.assertIn('1 without eligible candidates', '\n'.join(lines))

    def test_exploratory_only(self):
        self.day['trials'] = [dict(symbol='AI', trial='retest', signal='qualified')]
        self.assertEqual(s.diagnostics(self.load())['no_portfolio_candidates'], ['2026-12-17'])
        self.day['trials'][0]['trial'] = 'higher_low'
        self.assertFalse(s.diagnostics(self.load())['no_portfolio_candidates'])
