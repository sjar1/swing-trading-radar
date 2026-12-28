import unittest
from copy import deepcopy
from test_bot2_expansion import T,M,SYM,bar,frozen
from bot2_peer_range_shadow import separated,direction,audit
from bot2_data_confidence import PROXIES


def b(lo,hi):return dict(o=lo,c=hi,l=lo,h=hi,v=100)


class PeerRangeShadow(unittest.TestCase):
    def test_separation_and_no_invented_price(self):
        self.assertEqual(separated((1,2),(3,4)),1)
        self.assertEqual(separated((3,4),(1,2)),-1)
        self.assertEqual(separated((2,2),(2,2)),0)
        self.assertIsNone(separated((1,2),(2,3)))
        self.assertIsNone(separated((1,4),(2,3)))
        self.assertEqual(direction(None,None,b(1,2),b(3,4)),(None,1,1,'range_separated'))
        self.assertEqual(direction(b(1.5,1.5),None,b(1,3),b(2,4)),(None,None,1,'range_separated'))

    def test_invalid_conflict_and_original_preserved(self):
        self.assertEqual(direction(b(4,4),None,b(1,2),b(3,4)),(None,None,None,'native_conflict'))
        self.assertEqual(direction(b(4,4),b(5,5),b(1,2),b(3,4)),(1,None,1,'original_exact_conflict'))
        self.assertEqual(direction({'c':1},None,b(1,2),b(3,4)),(None,None,None,'invalid_minute'))
        self.assertEqual(direction(None,None,None,b(3,4)),(None,None,None,'native_unavailable'))

    def test_distinct_coverage_false_pass_and_abstention(self):
        f=frozen();f['prior'].sort();names=SYM+list(PROXIES)
        minute={s:{} for s in names};native={s:{} for s in names};sipm={s:{} for s in names};sipn={s:{} for s in names}
        for s in SYM[:200]:minute[s]={T+9*M:b(1,1),T+24*M:b(2,2)}
        for s in SYM[:450]:native[s]={T+5*M:b(.9,1.1),T+20*M:b(1.9,2.1)}
        # Native close rises but envelopes overlap on last 50, so hybrid abstains.
        for s in SYM[400:450]:native[s]={T+5*M:b(1,3),T+20*M:b(2,4)}
        # Consolidated declines on 300 names, tests that a safe-looking proxy can be wrong.
        for i,s in enumerate(SYM):sipm[s]={T+9*M:b(2,2),T+24*M:b(3,3) if i<200 else b(1,1)}
        before=deepcopy((minute,native,sipm,sipn));z=audit(f,minute,native,sipm,sipn,T+24*M);g=z['groups']['universe']
        self.assertEqual(z['entry_boundaries'],1);self.assertEqual(g['support']['range_separated'],200)
        self.assertEqual(g['support']['range_overlap'],50);self.assertEqual(g['support']['native_unavailable'],50)
        self.assertEqual(g['support']['original_minute_coverage_gate_pass'],0)
        self.assertEqual(g['support']['hybrid_range_coverage_gate_pass'],500)
        self.assertEqual(g['direction']['hybrid_missing_sip_disagree'],200)
        self.assertEqual(g['directional_risk']['50']['hybrid_range']['cells']['ref_fail_proxy_pass'],500)
        self.assertEqual((minute,native,sipm,sipn),before);self.assertNotIn(SYM[0],str(z))
        minute[SYM[0]][T+25*M]=bar()
        with self.assertRaises(ValueError):audit(f,minute,native,sipm,sipn,T+24*M)
