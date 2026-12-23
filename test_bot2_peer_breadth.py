import unittest
from test_bot2_expansion import T,M,SYM,bar,frozen
import bot2_peer_breadth as p
import bot2_data_cohort as cohort


def sample():
    f=frozen();f['prior'].sort()
    names=SYM+list(p.c.PROXIES)
    minute={s:{} for s in names};native={s:{} for s in names}
    for s in SYM[:200]:
        minute[s]={T+9*M:bar(10),T+24*M:bar(11)}
    for s in SYM[:450]:
        native[s]={T+5*M:bar(10),T+20*M:bar(11)}
    return f,minute,native


class Breadth(unittest.TestCase):
    def test_exact_bounds_and_threshold_equality(self):
        self.assertEqual(p.classify(100,50,30,60),'unknown')
        self.assertEqual(p.classify(100,75,60,60),'pass')
        self.assertEqual(p.classify(100,75,34,60),'fail')
        self.assertEqual(p.classify(100,75,35,60),'unknown')
        self.assertEqual(p.classify(100,0,0,50),'unknown')
        with self.assertRaises(ValueError):p.classify(100,101,0,50)

    def test_target_excluded(self):
        names={'A','B','C'};signs={'A':1,'B':0,'C':None}
        self.assertEqual(p.counts(names,signs,'A',p.totals(names,signs)),(2,1,0))
        self.assertEqual(p.counts(names,signs,'D',p.totals(names,signs)),(3,2,1))

    def test_sparse_minute_vs_native(self):
        f,m,n=sample();rows=p.directions(f,m,n,T+24*M)
        a=p.aggregate(f,rows)
        u=a['groups']['universe']
        self.assertEqual(a['entry_boundaries'],1)
        self.assertEqual(u['slots'],500)
        self.assertEqual(u['strict_peer_gate_pass'],0)
        self.assertEqual(u['native_gate_only'],500)
        self.assertEqual(u['thresholds']['60']['minute_unknown'],500)
        self.assertEqual(u['thresholds']['60']['native_pass'],500)
        self.assertNotIn(SYM[0],str(a))
        self.assertEqual(a['groups']['quality_cohort']['slots'],26)

    def test_cross_feed_observed_selection_bias(self):
        f,m,n=sample();left=p.directions(f,m,n,T+24*M)
        # Remaining names decline on SIP, making its full breadth below 50%.
        for s in SYM[200:]:m[s]={T+9*M:bar(10),T+24*M:bar(9)}
        right=p.directions(f,m,n,T+24*M)
        u=p.matched(f,left,right)['groups']['universe']
        self.assertEqual(u['direction_pairs'],{'agree':200,'iex_missing':300})
        self.assertEqual(u['native_direction_pairs'],{'agree':200,'disagree':250,'iex_missing':50})
        t=u['thresholds']['50']
        self.assertEqual(t['sip_fail'],500)
        self.assertEqual(t['iex_minute_observed_failed_gate_disagree'],500)
        self.assertEqual(t['iex_minute_bounds_unknown'],500)
        self.assertEqual(t['iex_cohort_bounds_disagree'],500)
        self.assertEqual(t['iex_native_bounds_disagree'],500)
        self.assertEqual(t['iex_native_observed_failed_gate_disagree'],500)

    def test_mismatched_cutoff_and_foreign_rows(self):
        f,m,n=sample()
        m[SYM[0]][T+25*M]=bar()
        with self.assertRaises(ValueError):p.directions(f,m,n,T+24*M)
        with self.assertRaises(ValueError):p.matched(f,{}, {'later':{}})
