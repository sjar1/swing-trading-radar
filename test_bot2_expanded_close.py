import unittest
import bot2_expanded_close as close


def sample():
    variants = {}
    for name in close.VARIANTS:
        variants[name] = dict(closed=[], completed=0, counts={}, net_cents=0,
            stress_cents=0, cost_grid_cents={str(i): 0 for i in close.COSTS})
    trade = dict(symbol='ABC', decision='2026-12-21T10:00:00-05:00',
                 exit_minute='2026-12-21T10:05:00-05:00', net=1.00, qty=10)
    variants['spread'].update(closed=[trade], completed=1, net_cents=100,
        stress_cents=80, cost_grid_cents={str(i): 100 - i * 10 for i in close.COSTS})
    return dict(mode='PAPER_DRY_RUN', orders_submitted=0, status='closed',
        session='2026-12-21', through='2026-12-21T15:59:00-05:00', variants=variants,
        available=500, events=1, skipped={'coverage': 2})


class ExpandedClose(unittest.TestCase):
    def test_summary(self):
        result = close.summarize([sample(), sample()])
        self.assertEqual(result['closed_sessions'], 1)
        row = result['variants']['spread']
        self.assertEqual(row['grid']['2'], 80)
        self.assertEqual(row['incremental']['2'], 80)
        self.assertEqual(row['stress_without_best_symbol'], 0)
        self.assertEqual(row['stress_without_best_day'], 0)

    def test_cost_mismatch(self):
        report = sample()
        report['variants']['spread']['cost_grid_cents']['2'] = 81
        with self.assertRaisesRegex(ValueError, 'reconciliation'):
            close.audit(report)

    def test_missing_variant(self):
        report = sample()
        report['variants'].pop('reference')
        with self.assertRaisesRegex(ValueError, '24'):
            close.audit(report)

    def test_conflict(self):
        a, b = sample(), sample()
        b['variants']['reference']['counts'] = {'unknown': 1}
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            close.summarize([a, b])

    def test_closed_only(self):
        report = sample()
        report['orders_submitted'] = 1
        with self.assertRaisesRegex(ValueError, 'zero-order'):
            close.audit(report)


if __name__ == '__main__':
    unittest.main()
