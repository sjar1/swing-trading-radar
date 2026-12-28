import unittest
from datetime import datetime,timedelta,timezone

from bot2_crossfeed_asof import review, M

O=datetime(2026,12,28,14,30,tzinfo=timezone.utc)
C=O+390*M
D=O+25*M
A=D+5*M
N=['AAA','BBB']
Q=['AAA']

def rec(source='iex',sym='AAA',i=0,label='open',price=10,volume=100,
        revision=None,arrival=None,unit='shares_per_minute'):
    end=O+(i+1)*M
    revision=revision if revision is not None else end
    arrival=arrival if arrival is not None else revision+timedelta(seconds=1)
    return dict(source=source,symbol=sym,label=O+(i+int(label=='close'))*M,
        revision_at=revision,received_at=arrival,o=price,h=price+.1,l=price-.1,c=price,
        v=volume,volume_unit=unit)

def run(rows,ds=(D,),a=A):
    return review(rows,N,Q,O,C,a,ds)

def entry(r,s='iex/open',g='quality',n=0):
    return r['entry_input_opportunities'][n]['sources'][s][g]

class CrossfeedTests(unittest.TestCase):
    def test_exact_variant_label_comparisons(self):
        # Distinct prices per minute make an accidental one-minute shift fail.
        rows=[rec(s,i=i,label=mode,price=10+i*.1) for s,mode in
            [('iex','open'),('sip','open'),('moomoo_rt','close'),('moomoo_kline','open')]
            for i in range(25)]
        r=run(rows)
        a=r['retrospective_matches']['moomoo_rt/close__moomoo_kline/open']['quality']
        b=r['retrospective_matches']['moomoo_rt/open__moomoo_kline/open']['quality']
        self.assertEqual((a['matched_price'],a['ohlc_agree'],a['normalized_volume_comparison']['normalized_volume_equal']),(25,25,25))
        # Wrong open-label mapping has no post-hypothetical-close revision.
        self.assertEqual((b['matched_price'],b['ohlc_agree']),(0,0))
        self.assertIsNone(r['retrospective_matches']['iex/open__moomoo_rt/close']['quality']['normalized_volume_comparison'])
        self.assertFalse(r['label_semantics_verified'])
        self.assertFalse(r['execution_admitted'])

    def test_strict_receive_cutoff_and_later_only(self):
        rows=[rec(i=i) for i in range(25)]
        # Last minute received later than the decision, so no strict 22 support.
        r=run(rows)
        a=entry(r)
        self.assertEqual(a['input_opportunities']['minute_price_count'],24)
        self.assertEqual(a['input_opportunities']['recent22_price'],0)
        self.assertEqual(a['later_only_price_minutes'],1)
        self.assertEqual(a['minute_status']['missing_asof'],1)
        # Packet exactly at cutoff is not prior either.
        rows[-1]=rec(i=24,arrival=D)
        self.assertEqual(entry(run(rows))['later_only_price_minutes'],1)

    def test_pre_close_and_late_correction_do_not_create_input(self):
        rows=[rec(i=i) for i in range(24)]
        rows[3]=rec(i=3,revision=O+4*M-timedelta(seconds=1))
        rows.append(rec(i=3,revision=D,arrival=D+timedelta(seconds=1)))
        a=entry(run(rows))
        self.assertEqual(a['minute_status']['no_post_close_revision'],1)
        self.assertEqual(a['later_only_price_minutes'],1)

    def test_latest_invalid_and_older_arrival(self):
        new=rec(i=0,price=0,revision=O+2*M)
        late_old=rec(i=0,revision=O+M,arrival=O+3*M)
        a=entry(run([new,late_old]))
        self.assertEqual(a['minute_status']['invalid_latest_price'],1)
        self.assertEqual(a['input_opportunities']['minute_price_count'],0)

    def test_conflicting_and_identical_revisions(self):
        a=rec(i=0); b={**a,'c':10.05}
        v=entry(run([a,b]))
        self.assertEqual(v['minute_status']['conflicting_revision'],1)
        self.assertEqual(entry(run([a,a]))['input_opportunities']['minute_price_count'],1)
        newer=rec(i=0,price=11,revision=O+2*M)
        self.assertEqual(entry(run([a,b,newer]))['input_opportunities']['minute_price_count'],1)

    def test_revision_received_late_not_used_earlier(self):
        old=rec(i=0); new=rec(i=0,price=0,revision=O+2*M,arrival=D+timedelta(seconds=1))
        r=run([old,new],ds=(D,A),a=A)
        self.assertEqual(entry(r,n=0)['input_opportunities']['minute_price_count'],1)
        self.assertEqual(entry(r,n=1)['minute_status']['invalid_latest_price'],1)

    def test_price_volume_separate_and_no_mixed_history(self):
        # One provider has first half, the other has second. No composite.
        rows=[rec(i=i) for i in range(12)]+[rec('moomoo_rt',i=i,label='close') for i in range(12,24)]
        v=run(rows)
        for s in ('iex/open','moomoo_rt/close'):
            self.assertEqual(entry(v,s)['input_opportunities']['recent22_price'],0)
        rows=[rec(i=i) for i in range(29)]
        rows[7]=rec(i=7,unit='cumulative')
        a=entry(run(rows,ds=(A,),a=A))
        self.assertEqual(a['input_opportunities']['minute_price_count'],29)
        self.assertEqual(a['input_opportunities']['minute_volume_count'],28)
        self.assertFalse(a['input_opportunities']['opening_to_decision_price_volume'])
        self.assertEqual(a['minute_status']['price_only'],1)

    def test_recent_window_distinct_from_opening_continuity(self):
        # At minute 30 the opening bar is absent. A fixed boundary cannot
        # know its last bar; the explicit delayed diagnostic can.
        rows=[rec(i=i) for i in range(1,30)]
        a=entry(run(rows,ds=(A,),a=A))
        self.assertEqual(a['input_opportunities']['minute_price_count'],28)
        self.assertEqual(a['input_opportunities']['opening_to_decision_price'],0)
        self.assertEqual(a['input_opportunities']['recent22_price'],0)
        self.assertEqual(a['minute_status']['missing_asof'],2)
        r=run(rows+[rec(i=30)],ds=(A,),a=A+timedelta(seconds=10))
        delayed=r['entry_input_opportunities'][0]['later_cutoff_sensitivity']['2']['sources']['iex/open']['quality']
        self.assertEqual(delayed['input_opportunities']['minute_price_count'],29)
        self.assertEqual(delayed['input_opportunities']['recent22_price_volume'],1)
        self.assertEqual(delayed['input_opportunities']['opening_to_decision_price_volume'],0)
        self.assertEqual(delayed['expected_symbol_minutes'],30)

    def test_delayed_entry_latency_sensitivity_not_backdated(self):
        rows=[rec(i=i) for i in range(25)]
        rows[-1]=rec(i=24,arrival=D+timedelta(seconds=2))
        r=run(rows)
        p=r['entry_input_opportunities'][0]
        self.assertEqual(entry(r)['input_opportunities']['recent22_price_volume'],0)
        self.assertEqual(p['later_cutoff_sensitivity']['2']['sources']['iex/open']['quality']['input_opportunities']['recent22_price_volume'],0)
        self.assertEqual(p['later_cutoff_sensitivity']['5']['sources']['iex/open']['quality']['input_opportunities']['recent22_price_volume'],1)
        self.assertEqual(p['later_cutoff_sensitivity']['5']['sources']['iex/open']['quality']['later_only_price_minutes'],0)
        self.assertEqual(run(rows,ds=(A,),a=A)['entry_input_opportunities'][0]['later_cutoff_sensitivity']['2']['status'],'unavailable_cutoff_not_observed')

    def test_missing_benchmarks_and_universe_not_shrunk(self):
        r=run([rec(sym='DIA')])
        self.assertEqual(entry(r,g='benchmarks')['expected_symbol_minutes'],100)
        self.assertEqual(entry(r,g='benchmarks')['minute_status']['missing_asof'],99)
        self.assertEqual(entry(r,g='universe')['expected_symbol_minutes'],50)
        self.assertEqual(entry(r,g='universe')['minute_status']['missing_asof'],50)
        self.assertFalse(r['volume_merged'])
        self.assertFalse(r['delayed_sip_live_substitution'])

    def test_direction_bounds_and_self_exclusion(self):
        # 6/8 endpoints: 4 up, 1 down, 1 flat; last-minute bar known
        # only after cutoff. Removing a known candidate leaves five peers.
        names=['AAA','BBB','CCC','DDD','EEE','FFF','GGG','HHH']
        rows=[]
        for j,sym in enumerate(names[:6]):
            rows.extend([rec(sym=sym,i=9,price=10),rec(sym=sym,i=24,price=11 if j<4 else 9 if j==4 else 10)])
        r=review(rows,names,names[:2],O,C,A,[D])
        v=r['entry_input_opportunities'][0]['later_cutoff_sensitivity']['2']['sources']['iex/open']['universe']
        b=v['same_source_15m_direction_bounds'];h=v['full_roster_peer_headroom']
        self.assertEqual((b['paired_endpoints'],b['up'],b['down'],b['flat'],b['missing']),(6,4,1,1,2))
        self.assertEqual((b['up_fraction_lower'],b['up_fraction_upper']),(.5,.75))
        self.assertEqual((h['required_peers'],h['candidates_with_paired_endpoints_and_peer_count'],
                          h['candidates_without_endpoints_but_peer_count']),(6,0,2))
        self.assertEqual(r['entry_input_opportunities'][0]['sources']['iex/open']['universe']['same_source_15m_direction_bounds']['missing'],8)

    def test_validate_fixed_scope(self):
        for row in (rec(sym='CCC'),rec(source='unknown'),rec(arrival=O),
                    {**rec(),'label':O+timedelta(seconds=2)}, {**rec(),'revision_at':'bad'}):
            with self.subTest(row=row):
                with self.assertRaises(ValueError):run([row])
        with self.assertRaises(ValueError):review([],N,['CCC'],O,C,A,[D])
        with self.assertRaises(ValueError):review([],N,Q,O,C,A,[D,D])
        with self.assertRaises(ValueError):review([],N,Q,O,C,A,[D+timedelta(seconds=1)])
        with self.assertRaises(ValueError):review([],N,Q,O,C-180*M,A,[D])

    def test_audit_cutoff_and_unchanged_scope(self):
        r=run([rec(i=0,arrival=A),rec(i=1)])
        self.assertEqual(r['timing']['not_known_at_audit_cutoff'],1)
        self.assertEqual(entry(r)['input_opportunities']['minute_price_count'],1)
        self.assertEqual(r['orders_submitted'],0)
        self.assertFalse(r['finality_verified'])

if __name__=='__main__':
    unittest.main()
