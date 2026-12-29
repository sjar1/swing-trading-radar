import unittest
from datetime import timedelta
from bot2_moomoo_regular_quote_pool import *
from bot2_ranked_data_challenger import VERSION
from test_bot2_moomoo_rest_benchmark_pilot import OPEN,CLOSE

def plan():
    # deterministic synthetic premarket ranking
    names=tuple('A'+chr(65+i//26)+chr(65+i%26) for i in range(500))
    return dict(version=VERSION,session=OPEN.date().isoformat(),opening=OPEN.isoformat(),closing=CLOSE.isoformat(),
        selection_published=(OPEN-timedelta(minutes=5)).isoformat(),snapshot_id='x',ranked=names,eligible=names[:465],
        ranked_sha256=digest(names),eligible_sha256=digest(names[:465]))
def item(s,t,**kw):
    r=dict(code=code(s),data_time=int(t.timestamp()*1000),data_date=t.astimezone(NY).date().isoformat(),
           last_price=10.5,open_price=10,high_price=11,low_price=9,volume=99,sec_status='NORMAL',suspension=False)
    r.update(kw);return r
def payload(rows,skip=()):
    return dict(ret_code=0,data=dict(quote_list=rows),skipped=list(skip))
def receipt(names,at,age=1,n=None):
    rows=[item(s,at-timedelta(seconds=age)) for s in names[:n] if s not in ()]
    return dict(names=names,requested_at=(at-timedelta(seconds=1)).isoformat(),received_at=at.isoformat(),payload=payload(rows))

class PoolTests(unittest.TestCase):
    def test_bounded_prior_batches(self):
        p=plan();a,b=batch_plan(p)
        self.assertEqual((len(a),len(b)),(400,69));self.assertEqual(a[-4:],BENCHMARKS)
        self.assertEqual(request_spec(a)['path'],'/api/v1.0/quote/stock-quote')
    def test_fresh_250(self):
        p=plan();a,b=batch_plan(p);t=OPEN+timedelta(minutes=20)
        q=select(p,[receipt(a,t)],t+timedelta(seconds=1))
        self.assertEqual(q['selected_count'],250);self.assertEqual(q['benchmark_age_counts']['2'],4)
        self.assertEqual(q['independently_timed_bbo'],0)
    def test_recheck_first_at_reserve_cutoff(self):
        p=plan();a,b=batch_plan(p);t=OPEN+timedelta(minutes=20)
        r=receipt(a,t,n=245)
        self.assertTrue(select(p,[r],t)['need_reserve'])
        q=select(p,[r,receipt(b,t+timedelta(seconds=6))],t+timedelta(seconds=6))
        self.assertEqual(q['selected_count'],69);self.assertEqual(q['shortfall'],181)
        self.assertEqual(q['selected_from_reserve'],69)
    def test_bad_timestamp_price_halt_and_skip(self):
        t=OPEN+timedelta(minutes=20);names=('AAA','AAB','AAC','AAD','AAE')
        r=read_context(payload([item('AAA',t+timedelta(seconds=1)),item('AAB',t,volume=0),item('AAC',t,suspension=True),
            item('AAD',t,data_time=0)],skip=[dict(code='US.AAE',reason='permission_denied')]),names,OPEN,CLOSE,t,t,t)
        self.assertEqual(r['ages'],{})
        self.assertEqual(r['statuses']['AAE'],'skipped_permission_denied')
    def test_duplicate_and_lookahead_rejected(self):
        t=OPEN+timedelta(minutes=20)
        with self.assertRaises(ValueError):read_context(payload([item('AAA',t),item('AAA',t)]),('AAA','BBB'),OPEN,CLOSE,t,t,t)
        with self.assertRaises(ValueError):read_context(payload([item('AAA',t)]),('AAA',),OPEN,CLOSE,t,t,t-timedelta(seconds=1))
if __name__=='__main__':unittest.main()
