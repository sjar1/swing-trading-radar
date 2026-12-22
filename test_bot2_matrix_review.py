import unittest
from copy import deepcopy
from test_bot2_expanded_close import sample
import bot2_matrix_review as m


def record():
    return dict(sample(),feed='iex',snapshot_id='test',
                watch=['ABC'],volume_probe={'blocks':{'10:00':{'valid':1}}})


class MatrixReview(unittest.TestCase):
    def test_matching_24_policies(self):
        a=record()
        b=deepcopy(a)
        b['variants']['spread']['closed'][0]['net']=2
        b['variants']['spread'].update(net_cents=200,stress_cents=180,
                cost_grid_cents={str(i):200-10*i for i in m.audit.COSTS})
        out=m.review([{'reference':a,'repaired_reference':b}],['2026-12-21'],'iex')
        row=out['comparisons']['repaired_reference']['variants']['spread']
        self.assertEqual(row['incremental']['2'],100)
        self.assertEqual(row['incremental_concentration']['without_symbol'],0)
        self.assertEqual(row['trial']['stress_per_trade'],180)
        self.assertEqual(len(out['comparisons']['repaired_reference']['variants']),24)

    def test_no_paired_session_not_zero_pnl(self):
        out=m.review([{'reference':record()}],['2026-12-21','2026-12-22'],'iex')
        self.assertIsNone(out['comparisons']['native14']['variants'])
        self.assertEqual(out['missing']['reference'],['2026-12-22'])

    def test_unknown_reference(self):
        b=dict(record(),policy='native14')
        out=m.review([{'reference':{'status':'unavailable','reason':'coverage'},
                       'experiments':{'native14':b}}],['2026-12-21'],'iex')
        self.assertEqual(out['unavailable']['reference']['2026-12-21'],'coverage')
        self.assertIsNone(out['comparisons']['native14']['variants'])

    def test_mismatched_snapshot(self):
        with self.assertRaisesRegex(ValueError,'snapshot'):
            m.review([{'reference':record(),'repaired_reference':dict(record(),snapshot_id='wrong')}],
                     ['2026-12-21'],'iex')

    def test_mismatched_feed(self):
        with self.assertRaisesRegex(ValueError,'identity'):
            m.review([{'reference':record(),'repaired_reference':dict(record(),feed='sip')}],
                     ['2026-12-21'],'iex')

    def test_mismatched_cutoff(self):
        with self.assertRaisesRegex(ValueError,'cutoff'):
            m.review([{'reference':record(),'repaired_reference':dict(record(),through='2026-12-21T12:00:00-05:00')}],
                     ['2026-12-21'],'iex')

    def test_bad_coverage(self):
        a=record()
        a['volume_probe']['blocks']['10:00']['valid']=2
        with self.assertRaisesRegex(ValueError,'volume blocks'):
            m.review([{'reference':a}],['2026-12-21'],'iex')


if __name__=='__main__':
    unittest.main()
