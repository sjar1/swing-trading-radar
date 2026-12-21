import unittest
import bot2_subset_review as s


class Subsets(unittest.TestCase):
    def test_incomplete(self):
        with self.assertRaises(ValueError):
            s.select({'2026-09-17':{}})

    def test_missing(self):
        c=dict(symbol='ABC',signal='qualified',decision='2026-10-01T10:00:00-04:00',
               qty=5,cost=.02,entry=10,stop=9.8,target=10.4,outcome='missing_update')
        a,_=s.replay({'2026-10-01':dict(rows=[c,c])},[])
        self.assertEqual(a['missing'],{'missing_update':1})
        self.assertEqual(a['missing_stop_scenario'],-120)
        self.assertEqual(a['completed'],0)

    def test_unfilled(self):
        c=dict(symbol='ABC',signal='qualified',decision='2026-10-01T10:00:00-04:00',
               qty=5,cost=.02,entry=10,stop=9.8,target=10.4,outcome='open_outside_limit')
        a,_=s.replay({'2026-10-01':dict(rows=[c])},[])
        self.assertEqual(a['missing'],{})
        self.assertEqual(a['missing_stop_scenario'],0)
