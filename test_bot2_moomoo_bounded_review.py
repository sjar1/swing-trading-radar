import json
import unittest
from datetime import timedelta
from test_bot2_moomoo_stream_review import kline, book, S, O, C, M, SEC
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,D,receipt
from bot2_ranked_data_challenger import freeze,batches,select_snapshot_pool,stream_plan
from bot2_moomoo_stream_review import review_stream
from bot2_moomoo_bounded_review import BoundedReview,TAIL,MESSAGE_LIMIT,benchmark_book_plan


class BoundedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=freeze(snapshot(),PUB,PRIOR)
        a,_=batches(p)
        cls.p=stream_plan(p,select_snapshot_pool(p,[receipt(a)],D),300)

    def make(self,**kw):return BoundedReview(self.p,O,C,S,**kw)
    def put(self,r,rec,size=100):
        return r.ingest(rec['received_at'],rec['frame'],size)
    def done(self,r):
        return r.finish(r.tail,transport_continuity_attested=True)

    def test_match_legacy_candidate_semantics_before_tail(self):
        r=self.make()
        frames=[kline('DIA',S,S+SEC),kline('DIA',S,S+M+SEC),
                kline('DIA',S+M,S+M+2*SEC),kline('DIA',S+M,S+2*M+SEC),
                book('DIA',S+3*M-2*SEC)]
        for f in frames:self.assertTrue(self.put(r,f))
        r.tick(S+3*M)
        old=review_stream(self.p,frames,O,C,S,S+3*M)
        cp=r.checkpoints[2]
        for name in ('open_label','close_label'):
            self.assertEqual(cp['labels'][name]['candidate_post_close'],old['labels'][name]['post_hypothetical_close_updates'])
            self.assertEqual(cp['labels'][name]['eligible_completed_windows'],60)
        self.assertEqual(cp['fresh_explicit_venue_symbols'],old['fresh_explicit_venue_book_symbols'])

    def test_tail_support_not_finality(self):
        r=self.make()
        for name in r.bars:
            self.assertTrue(self.put(r,kline(name,r.end-M,r.end+SEC)))
        for name in r.bars:
            self.assertTrue(self.put(r,kline(name,r.end,r.end+2*SEC)))
        out=self.done(r)
        self.assertEqual(out['reached_minute_boundaries'],5)
        for name in ('open_label','close_label'):
            self.assertEqual(out['actual_receipt']['labels'][name]['eligible_completed_windows'],150)
            self.assertEqual(out['actual_receipt']['labels'][name]['candidate_post_close'],30 if name=='open_label' else 60)
        self.assertFalse(out['final_bar_semantics_verified'])
        self.assertFalse(out['admitted_for_execution'])

    def test_byte_cap_incomplete_not_missing_minutes(self):
        r=self.make(wire_limit=150)
        self.put(r,kline('DIA',S,S+SEC),100)
        self.assertFalse(self.put(r,kline('DIA',S,S+2*SEC),100))
        out=r.finish(r.tail,transport_continuity_attested=True)
        self.assertEqual(out['stop_reason'],'wire_budget')
        self.assertEqual(out['reached_minute_boundaries'],0)
        self.assertEqual(out['actual_receipt']['labels']['open_label']['eligible_completed_windows'],0)
        self.assertEqual(out['actual_receipt']['labels']['open_label']['structural_or_unobserved'],150)
        self.assertFalse(out['transport_continuity'])
        self.assertEqual(out['wire_bytes'],200)

    def test_warmup_budget_and_message_and_frame_caps(self):
        r=self.make(frame_limit=1)
        self.assertTrue(r.ingest(S-SEC,{},50))
        self.assertFalse(r.ingest(S,{},50))
        self.assertEqual(r.stop_reason,'frame_budget')
        r=self.make()
        self.assertFalse(r.ingest(S,{},MESSAGE_LIMIT+1))
        self.assertEqual(r.stop_reason,'message_budget')

    def test_warmup_provider_error_fails_closed(self):
        r=self.make()
        self.assertFalse(r.ingest(S-SEC,{'ret_code':-11},100))
        self.assertEqual(r.finish(r.tail)['stop_reason'],'provider_error')

    def test_transport_loss_never_extends_horizon(self):
        r=self.make();r.tick(S+M+SEC)
        out=r.finish(S+4*M,reason='transport_lost')
        self.assertEqual(out['reached_minute_boundaries'],1)
        self.assertEqual(out['last_observed_through'],(S+M+SEC).isoformat())
        self.assertEqual(out['actual_receipt']['labels']['open_label']['eligible_completed_windows'],30)
        self.assertFalse(out['transport_continuity'])

    def test_unattested_tail_and_clock_regression(self):
        r=self.make()
        out=r.finish(r.tail)
        self.assertEqual(out['reached_minute_boundaries'],0)
        self.assertFalse(out['transport_continuity'])
        r=self.make();r.tick(S+M)
        self.assertFalse(r.tick(S))
        self.assertEqual(r.finish(r.tail)['stop_reason'],'clock_regression')

    def test_older_invalid_and_conflict_latest(self):
        r=self.make()
        a=kline('DIA',S,S+M+SEC)
        b=kline('DIA',S,S+M+SEC,close_price=10.4)
        for f in (a,b,a):self.put(r,f)
        self.put(r,kline('DIA',S,S+M,received=S+M+3*SEC))
        r.tick(S+2*M)
        self.assertEqual(r.checkpoints[1]['labels']['open_label']['invalid_latest'],1)
        self.assertEqual(r.counts['bar_older_ignored'],1)
        self.put(r,kline('DIA',S,S+2*M+SEC))
        self.put(r,kline('DIA',S,S+2*M+2*SEC,volume=0))
        self.assertEqual(self.done(r)['actual_receipt']['labels']['open_label']['invalid_latest'],1)
        self.assertEqual(r.checkpoints[1]['labels']['open_label']['invalid_latest'],1)

    def test_cutoff_exclusive_and_checkpoint_immutable(self):
        r=self.make()
        self.put(r,kline('DIA',S,S+M,received=S+2*M))
        self.assertEqual(r.checkpoints[1]['labels']['open_label']['candidate_post_close'],0)
        r.tick(S+3*M)
        self.assertEqual(r.checkpoints[2]['labels']['open_label']['candidate_post_close'],1)
        out=self.done(r)
        self.assertEqual(out['checkpoints'][1]['labels']['open_label']['candidate_post_close'],0)

    def test_unknown_venue_presence_census_no_inference(self):
        r=self.make()
        f=book('DIA',r.end,exchange=None,bid_list=[dict(price=9,volume=3,mpid='PRIVATE-MAKER')])
        self.put(r,f)
        out=self.done(r)
        self.assertEqual(out['schema_presence_counts']['book_venue_unknown'],1)
        self.assertEqual(out['schema_presence_counts']['book_top_bid_list_has_mpid'],1)
        self.assertNotIn('PRIVATE-MAKER',json.dumps(out))
        self.assertEqual(out['actual_receipt']['fresh_explicit_venue_symbols'],0)

    def test_malformed_numeric_and_fresh_explicit_book(self):
        r=self.make()
        self.put(r,kline('DIA',S,S+M,volume=10**1000))
        self.put(r,book('DIA',r.tail-3*SEC))
        out=self.done(r)
        self.assertEqual(out['actual_receipt']['labels']['open_label']['invalid_latest'],1)
        self.assertEqual(out['actual_receipt']['fresh_explicit_venue_symbols'],1)
        self.assertEqual(out['actual_receipt']['national_bbo'],0)

    def test_high_volume_stream_fixed_state(self):
        r=self.make()
        # 120,000 synthetic messages exceeding the original 32 MiB cap.
        # No raw frame list. Timestamps progress monotonically.
        for i in range(120_000):
            t=S+timedelta(milliseconds=2*i)
            name=r.bars[i%30]
            f=book(name,t,received=t,exchange=('ARCA','NASDAQ')[(i//30)%2])
            self.assertTrue(self.put(r,f,7000))
        out=self.done(r)
        self.assertEqual(out['wire_bytes'],840_000_000)
        self.assertEqual(out['frames'],120_000)
        self.assertEqual(out['state_high_water'],60)
        self.assertEqual(out['retained_raw_frames'],0)
        self.assertTrue(out['transport_continuity'])
        self.assertEqual(out['actual_receipt']['labels']['open_label']['candidate_post_close'],0)

    def test_benchmark_book_plan_keeps_minutes_and_limits_scope(self):
        p=benchmark_book_plan(self.p)
        self.assertEqual(p['allocated'],34)
        self.assertEqual(p['kline'],self.p['kline'])
        self.assertEqual(p['remaining'],self.p['remaining']+26)
        r=BoundedReview(p,O,C,S)
        sym=next(s for s in r.bars if s not in r.books)
        self.put(r,book(sym,S+SEC))
        self.assertEqual(r.counts['unrequested_or_malformed'],1)
        out=self.done(r)
        self.assertEqual(out['actual_receipt']['expected_explicit_venue_symbols'],4)
        self.assertFalse(out['admitted_for_execution'])

    def test_no_duplicate_finish(self):
        r=self.make();self.done(r)
        with self.assertRaises(ValueError):self.done(r)
        self.assertFalse(r.ingest(S,{},1))

if __name__=='__main__':unittest.main()
