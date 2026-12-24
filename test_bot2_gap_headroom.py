import unittest
from collections import Counter
from itertools import combinations
from copy import deepcopy
from bot2_gap_headroom import headroom,analyze
from bot2_entry_window_review import validate
from test_bot2_entry_window_review import fixture,auditrow

R=('benchmark_gap','minute_gap','peer_coverage')
def group(patterns):
    missing=Counter();sole=Counter();strict=multi=0
    for key,n in patterns.items():
        s=[] if key=='-' else key.split('|')
        for r in s:missing[r]+=n
        if not s:strict+=n
        elif len(s)==1:sole[s[0]]+=n
        else:multi+=n
    return dict(slots=sum(patterns.values()),strict_prequote_complete=strict,
                multiple_missing_inputs=multi,missing_input_slots=dict(missing),
                sole_missing_input_slots=dict(sole),missing_input_patterns=patterns)

class Gaps(unittest.TestCase):
    def test_all_subsets_bound_exact(self):
        # Exhaustively enumerate small histograms and all repair sets.
        masks=['-']+['|'.join(x) for k in range(1,4) for x in combinations(R,k)]
        for bits in range(1,256):
            g=group({m:1 for i,m in enumerate(masks) if bits>>i&1})
            old={k:v for k,v in g.items() if k!='missing_input_patterns'}
            for k in range(4):
                for rep in combinations(R,k):
                    exact=headroom(g,rep)['lower'];bound=headroom(old,rep)
                    self.assertLessEqual(bound['lower'],exact)
                    self.assertLessEqual(exact,bound['upper'])
    def test_single_repair_not_multi(self):
        g=group({'peer_coverage':2,'benchmark_gap|peer_coverage':4})
        self.assertEqual(headroom(g,['peer_coverage'])['upper'],2)
        self.assertEqual(headroom(g,['peer_coverage','benchmark_gap'])['lower'],6)
    def test_old_and_new_report_validation(self):
        r=fixture(dia=True)
        self.assertEqual(analyze(r)['feeds']['iex']['groups']['universe']['repair_sets']['benchmark_gap']['upper'],500)
        for feed,reason in [('iex','benchmark_gap'),('sip','prior_volume_unavailable')]:
            for g in auditrow(r,feed)['groups'].values():
                g['missing_input_patterns']={reason:g['slots']}
        self.assertEqual(analyze(r)['feeds']['iex']['groups']['universe']['repair_sets']['benchmark_gap']['method'],'exact_patterns')
        bad=deepcopy(r);auditrow(bad)['groups']['universe']['missing_input_patterns']={'peer_coverage':500}
        with self.assertRaisesRegex(ValueError,'patterns'):validate(bad,'iex')
    def test_unavailable_and_nonread_only(self):
        r=fixture();r['feeds']['iex']['quality'].pop('entry_window_audit')
        self.assertEqual(analyze(r)['feeds']['iex']['status'],'unavailable')
        r['orders_submitted']=1
        with self.assertRaises(ValueError):analyze(r)
