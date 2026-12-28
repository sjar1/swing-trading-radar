from datetime import timedelta
import unittest
from bot2_book_asof_review import review_books
from test_bot2_crossfeed_asof import O
from test_bot2_moomoo_asof_adapter import ms

S=O+timedelta(minutes=20)
D=S+timedelta(seconds=10)
E=S+timedelta(seconds=20)
N=['DIA','SPY','QQQ','IWM','AAA']
def book(t,venue='NASDAQ',sent=None,received=None,bid=10,ask=10.1,volume=100,symbol='DIA'):
    sent=sent if sent is not None else t
    received=received if received is not None else sent+timedelta(milliseconds=100)
    return dict(received_at=received,frame=dict(type='ORDER_BOOK',symbol='US.'+symbol,
        timestamp=ms(sent),data=dict(exchange=venue,data_time_ms=ms(t),
            bid_list=[dict(price=bid,volume=volume)],ask_list=[dict(price=ask,volume=volume)])))
def go(rows,intervals=((S,E),),ds=(D,)):
    return review_books(N,rows,intervals,ds)['cutoffs']

class BookReviewTests(unittest.TestCase):
    def test_freshness_and_explicit_venue_only(self):
        rows=[book(D-timedelta(seconds=5)),book(D-timedelta(seconds=1),venue='ARCA'),
              book(D-timedelta(milliseconds=200),venue=None,symbol='SPY')]
        r=go(rows)[0]
        self.assertEqual(r['fresh_any_explicit_venue_by_max_age_seconds'],{'1':1,'2':1,'5':1})
        self.assertEqual(r['both_explicit_venues_fresh_at_5s'],1)
        self.assertEqual(r['status_counts']['missing_explicit_venue'],4)

    def test_restart_does_not_inherit_prior_book_or_replay(self):
        second=D+timedelta(seconds=1)
        rows=[book(D-timedelta(seconds=1)),
              book(D-timedelta(seconds=1),sent=second,received=second+timedelta(milliseconds=100))]
        cuts=(D,D+timedelta(milliseconds=500),second+timedelta(seconds=1))
        a,b,c=go(rows,((S,D+timedelta(milliseconds=100)),(second,E)),cuts)
        self.assertEqual(a['fresh_any_explicit_venue_by_max_age_seconds']['5'],1)
        self.assertEqual(b['status_counts']['transport_not_attested'],5)
        self.assertEqual(c['status_counts']['invalid_or_conflicting_latest'],1)
        self.assertEqual(c['fresh_any_explicit_venue_by_max_age_seconds']['5'],0)

    def test_invalid_correction_and_old_reordered_message(self):
        t=D-timedelta(seconds=4)
        rows=[book(t),book(t+timedelta(seconds=1),bid=11,ask=10),
              book(t,received=D-timedelta(seconds=1))]
        r=go(rows)[0]
        self.assertEqual(r['status_counts']['invalid_or_conflicting_latest'],1)
        self.assertEqual(r['fresh_any_explicit_venue_by_max_age_seconds']['5'],0)

    def test_equal_send_conflict_and_boundary(self):
        t=D-timedelta(seconds=3)
        rows=[book(t),book(t,bid=9),book(D-timedelta(seconds=1),received=D)]
        r=go(rows)[0]
        self.assertEqual(r['status_counts']['invalid_or_conflicting_latest'],1)
        self.assertEqual(r['fresh_any_explicit_venue_by_max_age_seconds']['5'],0)

    def test_stale_and_missing_connection_distinct(self):
        a=go([book(D-timedelta(seconds=6))],ds=(D,E))
        self.assertEqual(a[0]['status_counts']['stale_explicit_venue'],1)
        self.assertEqual(a[1]['status_counts']['transport_not_attested'],5)

    def test_unknown_or_malformed_timing_fails_closed(self):
        with self.assertRaises(ValueError):go([book(D,sent=D+timedelta(seconds=1),received=D)])
        with self.assertRaises(ValueError):go([book(S+timedelta(seconds=1),symbol='ZZZ')])
        with self.assertRaises(ValueError):go([],((S,E),(D,E)))
        r=review_books(N,[],[],[D])
        self.assertEqual(r['cutoffs'][0]['status_counts']['transport_not_attested'],5)
        self.assertEqual(r['independently_timed_national_bbo'],0)
        self.assertFalse(r['execution_admitted'])



class RestBookReviewTests(unittest.TestCase):
    def payload(self,venue='NASDAQ',age=2,**kwargs):
        b=dict(exchange=venue,exchange_data_time_ms=ms(D-timedelta(seconds=age)),
               server_send_to_client_time_ms=ms(D-timedelta(milliseconds=300)),
               bid_flag=1,ask_flag=1,order_volume_precision=0,
               bid_list=[dict(price=10,volume=100)],ask_list=[dict(price=10.01,volume=200)])
        b.update(kwargs)
        return b

    def response(self,books,received=None,code='US.DIA'):
        return dict(requested_at=D-timedelta(seconds=1),received_at=received or D-timedelta(milliseconds=100),
            payload=dict(ret_code=0,data=[dict(code=code,books=books)]))

    def go(self,resp):
        from bot2_book_asof_review import review_rest_books
        from test_bot2_crossfeed_asof import C
        return review_rest_books({'DIA':resp},N,O,C,D)

    def test_real_field_shapes_and_distinct_venue_counts(self):
        r=self.go(self.response([self.payload(),self.payload('ARCA',age=1)]))
        self.assertEqual(r['both_explicit_venues_fresh_at_5s'],1)
        self.assertEqual(r['fresh_any_explicit_venue_by_max_age_seconds'],{'1':1,'2':1,'5':1})
        self.assertEqual(r['status_counts']['not_sampled'],4)
        self.assertEqual(r['independently_timed_national_bbo'],0)

    def test_stale_unknown_and_duplicate_not_imputed(self):
        self.assertEqual(self.go(self.response([self.payload(age=6)]))['status_counts']['stale'],1)
        self.assertEqual(self.go(self.response([self.payload('UTP')]))['status_counts']['missing_explicit_venue'],1)
        self.assertEqual(self.go(self.response([self.payload(),self.payload()]))['status_counts']['invalid_or_ambiguous'],1)

    def test_bad_flags_spread_and_times(self):
        for changes in (dict(bid_flag=0),dict(exchange_data_time_ms=0),
            dict(server_send_to_client_time_ms=ms(D+timedelta(seconds=1))),
            dict(bid_list=[dict(price=20,volume=100)]),dict(order_volume_precision=None)):
            self.assertEqual(self.go(self.response([self.payload(**changes)]))['status_counts']['invalid_or_ambiguous'],1)

    def test_actual_receipt_cutoff_and_foreign_symbol(self):
        self.assertEqual(self.go(self.response([self.payload()],received=D))['status_counts']['not_known_asof'],1)
        self.assertEqual(self.go(self.response([self.payload()],code='US.SPY'))['status_counts']['unavailable_or_malformed'],1)

if __name__=='__main__':unittest.main()
