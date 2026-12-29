import unittest
from datetime import timedelta
from bot2_deferred_quote_evidence import review,first_minute_path_constraint
from test_bot2_crossfeed_asof import O,C,D
from test_bot2_moomoo_cohort_pilot import C as COHORT

SYM=COHORT[0];S=D-timedelta(seconds=10);E=D+timedelta(seconds=9)
PLAN=dict(symbol=SYM,decision=D,limit=10.02,stop=9.70,target=10.50,qty=10,original_candidate_qualified=True)
def quote(offset,bid=10,ask=10.01,receive=None,feed='iex',sym=SYM,bs=100,az=100):
    t=D+timedelta(seconds=offset)
    return dict(feed=feed,symbol=sym,received_at=receive if receive is not None else t+timedelta(milliseconds=100),
                quote=dict(t=t,bp=bid,ap=ask,bs=bs,**{'as':az}))
def run(rows,spans=((S,E),),a=E,plans=(PLAN,)):
    r=review(rows,spans,COHORT,plans,O,C,a,[D])
    return r,r['entries'][0]['cutoffs'] if r['entries'] else None

class DeferredQuoteTests(unittest.TestCase):
    def test_exact_prior_and_post_separate(self):
        raw=[quote(-1),quote(1),quote(4),quote(6,bid=10.01,ask=10.02)]
        r,v=run(raw)
        for cut in ('0','5'):
            self.assertEqual(v[cut]['prior_status'],'fresh')
            self.assertTrue(v[cut]['tight_execution_guard'])
            self.assertEqual(v[cut]['post_status'],'first_post_update_observed')
            self.assertTrue(v[cut]['displayed_post_price_support'])
        self.assertFalse(r['fill_verified'])
        self.assertFalse(r['execution_admitted'])

    def test_late_prior_not_usable_at_origin(self):
        r,v=run([quote(-1,receive=D),quote(1),quote(4),quote(6)])
        self.assertEqual(v['0']['prior_status'],'no_prior_quote')
        self.assertEqual(v['5']['prior_status'],'fresh')

    def test_invalid_or_stale_latest_does_not_fall_back(self):
        _,v=run([quote(-7),quote(1),quote(4,bid=11,ask=10),quote(6)])
        self.assertEqual(v['0']['prior_status'],'stale')
        self.assertEqual(v['5']['prior_status'],'invalid_latest_quote')

    def test_duplicate_and_conflicting_post_update(self):
        r,v=run([quote(-1),quote(1),quote(1,receive=D+timedelta(seconds=1.2)),quote(4),quote(6)])
        self.assertEqual(r['counts']['identical_repeat'],1)
        self.assertEqual(v['0']['post_status'],'first_post_update_observed')
        _,v=run([quote(-1),quote(1),quote(1,ask=10.02,receive=D+timedelta(seconds=1.2))])
        self.assertEqual(v['0']['post_status'],'ambiguous_first_post_update')

    def test_first_bad_post_quote_never_skip_to_favorable(self):
        _,v=run([quote(-1),quote(.5,ask=9.99),quote(1)])
        self.assertEqual(v['0']['post_status'],'invalid_first_post_update')
        _,v=run([quote(-1),quote(.5,bid=10.03,ask=10.04),quote(1)])
        self.assertFalse(v['0']['displayed_post_price_support'])

    def test_transport_gap_and_incomplete_tail(self):
        _,v=run([quote(-1),quote(1),quote(4)],spans=((S,D+timedelta(seconds=1.5)),))
        self.assertEqual(v['0']['post_status'],'post_window_unobserved')
        self.assertEqual(v['5']['prior_status'],'transport_not_attested')
        _,v=run([quote(-1),quote(1),quote(4)],spans=((S,D+timedelta(seconds=2)),(D+timedelta(seconds=3),E)))
        self.assertEqual(v['5']['prior_status'],'fresh')
        self.assertEqual(v['5']['post_status'],'no_post_update')

    def test_wrong_feed_foreign_symbol_and_future(self):
        for q in (quote(-1,feed='sip'),quote(-1,feed='moomoo'),quote(-1,sym='DIA'),
                  quote(1,receive=D)):
            with self.assertRaises(ValueError):run([q])
        with self.assertRaises(ValueError):run([],plans=(PLAN,PLAN))

    def test_midminute_full_ohlc_cross_ambiguous(self):
        bar=dict(t=D,o=10,h=10.7,l=9.6,c=10.1,v=100)
        self.assertEqual(first_minute_path_constraint(bar,D+timedelta(seconds=6),9.7,10.5),
                         'ambiguous_pre_or_post_fill_cross')
        self.assertEqual(first_minute_path_constraint(bar,D,9.7,10.5),
                         'full_minute_cross_sequence_and_fill_unverified')
        self.assertEqual(first_minute_path_constraint({**bar,'h':10.4,'l':9.8},D+timedelta(seconds=6),9.7,10.5),
                         'full_range_no_cross_diagnostic')
        self.assertEqual(first_minute_path_constraint(None,D,9.7,10.5),'missing_or_invalid_minute')
        with self.assertRaises(ValueError):first_minute_path_constraint({**bar,'t':D-M},D,9.7,10.5)

from bot2_crossfeed_asof import M
if __name__=='__main__':unittest.main()
