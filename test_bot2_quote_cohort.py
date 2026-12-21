import unittest
import bot2_quote_cohort as q
import bot2_close_review as c


class Quote(unittest.TestCase):
    def test_freeze(self):
        rows=[dict(signal='qualified',symbol='A',decision=i,quote_status='ok') for i in range(5)]
        rows[-1]['quote_status']='no_valid_update'
        d={q.s.CUT:dict(rows=rows[:4],trials=rows[:4]),'2026-10-01':dict(rows=rows,trials=[])}
        self.assertEqual(q.freeze(d),[])
        d[q.s.CUT]['rows']=rows
        self.assertEqual(q.freeze(d),['A'])
        rows[0]['quote_status']='no_valid_update'
        self.assertEqual(q.freeze(d),[])

    def test_conflicting_duplicates(self):
        a=dict(signal='qualified',symbol='A',decision=1,quote_status='ok')
        with self.assertRaises(ValueError):
            q.freeze({q.s.CUT:dict(rows=[a],trials=[dict(a,quote_status='no_valid_update')])})

    def test_old_snapshots(self):
        a=c.classify(dict(unknown=6,counts=dict(unknown=2)))
        self.assertEqual(a['unpriced'],{'unspecified':2})
        self.assertEqual(a['missing'],0)

    def test_breakdown(self):
        a=c.classify(dict(counts=dict(unknown=3),unpriced=dict(pending=1,missing_bar=1,missing_update=1)))
        self.assertEqual((a['missing'],a['pending']),(2,1))
        with self.assertRaises(ValueError):
            c.classify(dict(counts=dict(unknown=3),unpriced=dict(pending=1)))
