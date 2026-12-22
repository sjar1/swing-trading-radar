import unittest
from bot2_volume_reconcile import reconcile

class Audit(unittest.TestCase):
    def setUp(self):
        self.p=dict(comparable=1,disagree=0,extra_usable=1,extra_above_125=1,missing_native=0)
        self.r=dict(mode='PAPER_DRY_RUN',orders_submitted=0,feed='iex',status='partial',
            session='2026-12-22',through='2026-12-22T10:01:00-05:00',watch=['A','B'],
            volume_probe=dict(blocks={'2026-12-22T10:00:00-05:00':dict(valid=1,missing_current_volume=1)}),
            source_quality=dict(native_volume=dict(status='ok',data=self.p)))

    def test_conflict(self):
        self.p['disagree']=1
        self.assertEqual(reconcile(self.r)['native_confirmed'],1)

    def test_missing(self):
        del self.r['source_quality']
        self.assertIsNone(reconcile(self.r)['native_confirmed'])

    def test_different_windows(self):
        self.p['missing_native']=1
        with self.assertRaises(ValueError):
            reconcile(self.r)

    def test_watch(self):
        self.r['watch'].append('C')
        with self.assertRaises(ValueError):
            reconcile(self.r)
