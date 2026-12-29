import unittest
from datetime import timedelta
from bot2_crossfeed_peer_agreement import pair_audit,review
from test_bot2_crossfeed_asof import O,C,D,M,rec

N=['AAA','BBB','CCC','DDD','EEE','FFF','GGG','HHH']
Q=N[:2]
A=D+25*M

def endpoint(source,sym,first,last,mode='open',lag=1):
    return [rec(source,sym,i,mode,price,revision=O+(i+1)*M,arrival=O+(i+1)*M+timedelta(seconds=lag))
            for i,price in ((9,first),(24,last))]

def detail(rows,lag='2',mode='moomoo_kline/open',a=A):
    return review(rows,N,Q,O,C,a,[D])['entries'][0]['delays'][lag]['hypotheses'][mode]

class PeerAgreementTests(unittest.TestCase):
    def test_disjoint_memberships_and_conflict_abstention(self):
        base=dict(zip(N,[1,1,1,None,None,None,0,None]))
        alt=dict(zip(N,[1,-1,None,1,-1,None,0,None]))
        ref=dict(zip(N,[1,-1,1,1,None,-1,0,None]))
        x=pair_audit(N,Q,base,alt,ref,True)['groups']['universe']
        self.assertEqual(x['members'],dict(both_missing=2,iex_only=1,alternate_only=2,both_agree=2,conflict=1))
        self.assertEqual(x['views']['conflict_abstaining_complement']['distinct'],5)
        self.assertEqual(x['alternate_only_reference'],dict(agree=1,disagree=0,unknown=1))
        self.assertEqual(x['conflict_reference']['alternate_agree'],1)

    def test_target_exclusion_full_roster_not_cohort(self):
        base=dict.fromkeys(N);alt=dict(zip(N,[1]*6+[None,None]));ref=dict.fromkeys(N,1)
        x=pair_audit(N,Q,base,alt,ref,True)
        self.assertEqual(x['expected_peers'],7);self.assertEqual(x['required_other_peers'],6)
        u=x['groups']['universe']['views']['conflict_abstaining_complement']
        self.assertEqual(u['target_peer_count_passes'],2) # self observed -> only five other peers
        self.assertEqual(u['risk']['60']['ref_pass_proxy_pass'],2)
        self.assertEqual(x['groups']['quality_cohort']['views']['alternate']['target_peer_count_passes'],0)

    def test_known_false_and_unresolved_passes_distinguished(self):
        base=dict.fromkeys(N);alt=dict.fromkeys(N,1)
        x=pair_audit(N,Q,base,alt,dict.fromkeys(N,-1),True)
        self.assertEqual(x['groups']['universe']['views']['alternate']['risk']['65']['ref_fail_proxy_pass'],8)
        x=pair_audit(N,Q,base,alt,dict.fromkeys(N),False)
        self.assertEqual(x['groups']['universe']['views']['alternate']['risk']['65']['ref_unknown_proxy_pass'],8)

    def test_price_endpoints_never_mix_across_sources(self):
        rows=[endpoint('iex','AAA',10,11)[0],endpoint('moomoo_kline','AAA',10,11)[1]]
        x=detail(rows)['groups']['quality_cohort']
        self.assertEqual(x['members']['both_missing'],2)
        self.assertEqual(x['views']['conflict_abstaining_complement']['distinct'],0)

    def test_cutoff_and_label_hypotheses_are_separate(self):
        rows=endpoint('moomoo_kline','AAA',10,11,'close',2)+endpoint('iex','AAA',10,11)
        self.assertEqual(detail(rows,'0','moomoo_kline/close')['groups']['quality_cohort']['members']['both_missing'],2)
        self.assertEqual(detail(rows,'2','moomoo_kline/close')['groups']['quality_cohort']['members']['iex_only'],1)
        self.assertEqual(detail(rows,'5','moomoo_kline/close')['groups']['quality_cohort']['members']['both_agree'],1)
        self.assertEqual(detail(rows,'5','moomoo_kline/open')['groups']['quality_cohort']['members']['iex_only'],1)

    def test_later_sip_reference_not_backdated_and_no_next_minute(self):
        rows=endpoint('moomoo_kline','AAA',10,11)+endpoint('sip','AAA',10,11,lag=20*60)
        early=detail(rows,a=D+5*M);self.assertFalse(early['reference_cutoff_mature'])
        self.assertEqual(early['groups']['quality_cohort']['alternate_only_reference']['unknown'],1)
        late=detail(rows);self.assertTrue(late['reference_cutoff_mature'])
        self.assertEqual(late['groups']['quality_cohort']['alternate_only_reference']['agree'],1)
        # A later next-minute bar must not alter the earlier decision.
        rows+=[rec('moomoo_kline','AAA',25,price=1)]
        self.assertEqual(detail(rows)['groups']['quality_cohort']['alternate_only_reference']['agree'],1)

    def test_invalid_or_conflicting_latest_never_counts(self):
        rows=endpoint('iex','AAA',10,11)+endpoint('moomoo_kline','AAA',10,11)
        rows+=[rec('moomoo_kline','AAA',24,price=9,arrival=D+timedelta(seconds=2))]
        self.assertEqual(detail(rows,'5')['groups']['quality_cohort']['members']['iex_only'],1)

    def test_missing_cutoff_and_strict_scope(self):
        x=review([],N,Q,O,C,D,[D])
        self.assertEqual(x['entries'][0]['delays']['5']['status'],'unavailable_cutoff_not_observed')
        self.assertFalse(x['execution_admitted']);self.assertEqual(x['orders_submitted'],0)
        for maps in ((dict.fromkeys(N,True),dict.fromkeys(N),dict.fromkeys(N)),
                     (dict.fromkeys(N),dict.fromkeys(N),dict.fromkeys(N,1))):
            with self.assertRaises(ValueError):pair_audit(N,Q,*maps,False)
        with self.assertRaises(ValueError):review([],N,Q,O,C,A,[O+20*M])
        with self.assertRaises(ValueError):review([rec(sym='ZZZ')],N,Q,O,C,A,[D])

if __name__=='__main__':unittest.main()
