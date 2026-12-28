import itertools
import unittest
from collections import defaultdict
from bot2_peer_recovery_budget import gate_budget,distinct,overlap_conditioned


class PeerRecoveryBudget(unittest.TestCase):
    def test_sharp_exhaustive(self):
        for n in range(2,7):
            for g in range(1,n):
                for b in range(1,4):
                    states=defaultdict(list)
                    for o in itertools.product(range(n+1),repeat=b):
                        p=sum(0 if v<g else n-g if v==g else n for v in o)
                        states[sum(o),p].append((sum(v>g for v in o),sum(v==g for v in o),sum(v<g for v in o),sum(max(0,g+1-v) for v in o)))
                    for (observed,p),rows in states.items():
                        r=gate_budget(n,b,observed,p,g)
                        for i,key in enumerate(('fully_covered_boundaries','marginal_boundaries','failed_boundaries','additional_distinct_for_every_target')):
                            self.assertEqual(r[key],[min(v[i] for v in rows),max(v[i] for v in rows)])

    def test_target_exclusion_and_cohort(self):
        # N=500, total O=1311 over 7 boundaries and cohort support 153.
        d=distinct(500,26,7,654189,33933)
        self.assertEqual(d,dict(universe=1311,cohort=153,remainder=1158))
        self.assertEqual(gate_budget(500,7,1311,0)['additional_distinct_for_every_target'],[1321,1321])
        self.assertEqual(gate_budget(500,1,375,125)['additional_distinct_for_every_target'],[1,1])
        self.assertEqual(gate_budget(500,1,376,500)['additional_distinct_for_every_target'],[0,0])
        for args in ((500,26,7,654190,33933),(500,26,7,654189,1)):
            with self.assertRaises(ValueError):distinct(*args)
        with self.assertRaises(ValueError):gate_budget(500,1,375,500)

    def test_conditioning_is_sharper_and_checks_margins(self):
        # Minute directions exist solely where SIP present; native solely where absent.
        a={'agree':5,'both_missing':5};b={'iex_missing':5,'sip_missing':5}
        r=overlap_conditioned(10,5,5,5,a,b)
        self.assertEqual(r['cells']['sip_only'],[5,5]);self.assertEqual(r['cells']['both_present'],[0,0])
        with self.assertRaises(ValueError):overlap_conditioned(10,4,5,5,a,b)

    def test_real_style_peer_counts(self):
        self.assertEqual(distinct(500,26,15,1432130,74284),dict(universe=2870,cohort=336,remainder=2534))
        self.assertEqual(gate_budget(500,15,2870,0)['additional_distinct_for_every_target'],[2770,2770])
