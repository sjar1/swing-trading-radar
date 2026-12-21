import unittest
import bot2_missing_review as audit


class Missing(unittest.TestCase):
    def test_missing_remains_unpriced(self):
        c=dict(symbol='AA',signal='qualified',decision='2026-09-17T10:15:00-04:00',
               entry=10,stop=9.8,target=10.4,ask=10,bid=9.99,cost=.02,qty=5,
               outcome='missing_update',quote_status='no_valid_update')
        out=audit.audit({'2026-09-17':dict(rows=[c,c,dict(c,symbol='AB',ask=10.02)])})
        self.assertEqual(out['prior']['sessions'],0)
        self.assertEqual(out['later']['prior_ask'],{'above_wide':1,'at_or_below_one_cent_or_less':1})
        self.assertEqual(out['later']['counts']['completed'],0)
        self.assertEqual(out['later']['counts']['missing_update'],2)
