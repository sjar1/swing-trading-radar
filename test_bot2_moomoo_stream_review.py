from datetime import timedelta
import unittest
from test_bot2_ranked_data_challenger import O,C,A,D,N,PRIOR,PUB,snapshot,receipt
from bot2_ranked_data_challenger import freeze,batches,select_snapshot_pool,stream_plan
from bot2_moomoo_stream_review import review_stream

S=A
T=S+timedelta(minutes=3)
M=timedelta(minutes=1)
SEC=timedelta(seconds=1)


def ms(t):return int(t.timestamp()*1000)
def kline(sym,label,sent,received=None,**kw):
    x=dict(time_ms=ms(label),open_price=10,high_price=11,low_price=9,close_price=10.25,volume=100)
    x.update(kw)
    return dict(received_at=(received or sent+SEC).isoformat(),frame=dict(timestamp=ms(sent),type='KLINE',symbol='US.'+sym,data=dict(period='1m',adjust='none',kl_list=[x])))

def book(sym,sent,data_time=None,received=None,**kw):
    x=dict(exchange='ARCA',data_time_ms=ms(data_time or sent),ask_list=[dict(price=10.01,volume=100)],bid_list=[dict(price=9.99,volume=100)])
    x.update(kw)
    return dict(received_at=(received or sent+SEC).isoformat(),frame=dict(timestamp=ms(sent),type='ORDER_BOOK',symbol='US.'+sym,data=x))


class StreamReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=freeze(snapshot(),PUB,PRIOR)
        a,_=batches(p)
        v=select_snapshot_pool(p,[receipt(a)],D)
        cls.proposal=stream_plan(p,v,300)

    def audit(self,frames):
        return review_stream(self.proposal,frames,O,C,S,T)

    def test_both_time_labels_and_no_final_claim(self):
        x=self.audit([kline('DIA',S+M,S+M+SEC)])
        self.assertEqual(x['labels']['open_label']['post_hypothetical_close_updates'],0)
        self.assertEqual(x['labels']['close_label']['post_hypothetical_close_updates'],1)
        self.assertEqual(x['labels']['close_label']['expected'],90)
        self.assertEqual(x['labels']['close_label']['missing_or_unfinalized'],89)
        self.assertFalse(x['final_bar_semantics_verified']);self.assertFalse(x['admitted_for_execution'])
        x=self.audit([kline('DIA',S+M,S+M+SEC),kline('DIA',S+M,S+2*M+SEC)])
        self.assertEqual(x['labels']['open_label']['post_hypothetical_close_updates'],1)
        self.assertEqual(x['labels']['close_label']['post_hypothetical_close_updates'],1)

    def test_late_future_and_unrequested_frames(self):
        a=kline('DIA',S+M,S+M+SEC,received=S+M)
        b=kline('ZZZ',S+M,S+2*M)
        c=kline('DIA',S+M,T-SEC,received=T)
        x=self.audit([a,b,c])
        self.assertEqual(x['frame_counts'],dict(invalid_send_time=1,unrequested_or_malformed=1,outside_observation_window=1))
        self.assertEqual(x['labels']['open_label']['post_hypothetical_close_updates'],0)
        with self.assertRaises(ValueError):self.audit([b,a])

    def test_revisions_conflicts_and_invalid_latest_remain_unknown(self):
        a=kline('DIA',S+M,S+2*M+SEC)
        b=kline('DIA',S+M,S+2*M+SEC,close_price=10.4)
        x=self.audit([a,a,b])
        self.assertEqual(x['frame_counts']['identical_repeat'],1)
        self.assertEqual(x['frame_counts']['conflicting_same_send'],1)
        self.assertEqual(x['labels']['open_label']['post_hypothetical_close_updates'],0)
        x=self.audit([a,kline('DIA',S+M,S+2*M+2*SEC,volume=0)])
        self.assertEqual(x['labels']['close_label']['invalid_or_conflicting_latest'],1)
        self.assertEqual(x['labels']['close_label']['post_hypothetical_close_updates'],0)

    def test_book_freshness_venue_and_no_national_bbo(self):
        x=self.audit([book('SPY',T-10*SEC),book('DIA',T-4*SEC),book('DIA',T-3*SEC,exchange='NASDAQ'),book('QQQ',T-2*SEC,exchange=None)])
        self.assertEqual(x['fresh_explicit_venue_book_symbols'],1)
        self.assertEqual(x['fresh_explicit_venue_books'],2)
        self.assertEqual(x['book_symbols_without_fresh_explicit_venue'],29)
        self.assertEqual(x['frame_counts']['unknown_venue_book'],1)
        self.assertEqual(x['independently_timed_national_bbo'],0)
        x=self.audit([book('DIA',T-4*SEC),book('DIA',T-2*SEC,ask_list=[])])
        self.assertEqual(x['fresh_explicit_venue_book_symbols'],0)

    def test_same_send_conflict_book_and_bad_stream_plan(self):
        x=self.audit([book('DIA',T-3*SEC),book('DIA',T-3*SEC,ask_list=[dict(price=11,volume=100)])])
        self.assertEqual(x['fresh_explicit_venue_books'],0)
        p=dict(self.proposal);p['allocated']=301
        with self.assertRaises(ValueError):review_stream(p,[],O,C,S,T)
        with self.assertRaises(ValueError):review_stream(self.proposal,[],O,C,S,T+SEC)

if __name__=='__main__':unittest.main()
