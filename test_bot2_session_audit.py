from copy import deepcopy
import unittest
from test_bot2_audit import sample
import bot2_session_audit as audit


class Sessions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=sample()
        cls.base["frozen_at"]=cls.base["through"][:11]+"09:00:00-05:00"

    def test_overlap(self):
        r=deepcopy(self.base)
        later=deepcopy(r)
        later['through']=r['through'][:11]+'11:00:00-05:00'
        a=audit.collect([later,r,r])[r['session']]
        self.assertEqual(a['snapshots'],2)
        self.assertEqual(a['latest']['through'],later['through'])
        self.assertFalse(a['latest']['paired_close'])

    def test_frozen(self):
        first=deepcopy(self.base)
        second=deepcopy(first)
        second['watch']={}
        with self.assertRaisesRegex(ValueError,'Watchlist'):
            audit.collect([first,second])

    def test_late(self):
        r=deepcopy(self.base)
        r['frozen_at']=r['through']
        with self.assertRaisesRegex(ValueError,'Universe'):
            audit.check(r)

    def test_ahead(self):
        r=deepcopy(self.base)
        r['bridge']=dict(through=r['through'][:11]+'11:00:00-05:00')
        with self.assertRaisesRegex(ValueError,'cutoff'):
            audit.check(r)

    def test_coverage(self):
        r=deepcopy(self.base)
        model=dict(signals=1,trades=[],costs_cents={str(i):0 for i in (0,1,2,3,5)})
        group=dict(stages=dict(missing_adx=1),models=dict(native=model,adx=model))
        r['bridge']=dict(feeds=dict(iex=dict(original=group,quality=group)))
        with self.assertRaisesRegex(ValueError,'coverage'):
            audit.check(r)
