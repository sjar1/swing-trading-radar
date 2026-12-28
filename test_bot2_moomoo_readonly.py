import copy
from datetime import datetime, timedelta, timezone
import unittest
from bot2_moomoo_readonly import permission_receipt, snapshot_requests, minute_request, snapshot_receipt, minute_receipt

O=datetime(2026,12,28,14,30,tzinfo=timezone.utc)
C=O+timedelta(minutes=390)
A=O+timedelta(minutes=5,seconds=1)
T=O+timedelta(minutes=5)

def ms(t):return int(t.timestamp()*1000)
def snap(s='DIA',**kw):
    return dict(code='US.'+s,update_time=ms(A),data_date='2026-12-28',last_price=500,bid_price=499.99,ask_price=500.01,bid_vol=100,ask_vol=150,sec_status='NORMAL',suspension=False,**kw)
def payload(rows,**kw):return dict(ret_code=0,data={'snapshot_list':rows},**kw)
def price(t,**kw):
    p=dict(time=ms(t),open=100,high=101,low=99,cur_price=100.5,volume=100)
    p.update(kw);return p

def minute(rows,precision=0,section='US_REGULAR',symbol='DIA'):
    return dict(ret_code=0,data=dict(volume_precision=precision,section_list=[dict(code='US.'+symbol,trade_section=section,point_list=rows)]))

class MoomooReceipt(unittest.TestCase):
    def test_snapshot_plan(self):
        names=['A'+chr(65+i//26)+chr(65+i%26) for i in range(504)]
        req=snapshot_requests(names)
        self.assertEqual([len(r['body']['code_list']) for r in req],[400,104]);self.assertTrue(all(r['path'].endswith('/quote/snapshot') for r in req))
    def test_no_invalid_symbol_or_roster(self):
        for x in ([],['DIA','DIA'],['US.DIA'],['A/B'],['AAPL270115C200000']):
            with self.subTest(x=x),self.assertRaises(ValueError):snapshot_requests(x)
        self.assertEqual(minute_request('DIA')['query'],{'request_section':'NORMAL'})
    def test_permission_receipt_minimizes_data(self):
        x=dict(ret_code=0,data=dict(open_api_granted=True,uid=123,token='SECRET',quotas=dict(sub_limit=300,history_kline_limit=300),us_lv2_books=dict(nasdaq_totalview=True,arca=True)))
        r=permission_receipt(x);self.assertEqual(r['sub_limit_total'],300);self.assertEqual(r['us_stock_level'],'unverified');self.assertNotIn('uid',str(r));self.assertNotIn('SECRET',str(r));self.assertEqual(r['remaining_quota'],'not_verified')
        x['data']['markets']=[dict(market='US',items=[dict(key='us_stock',category='stock',level='LV3')])];self.assertEqual(permission_receipt(x)['us_stock_level'],'LV3')
    def test_permission_errors_fail(self):
        self.assertEqual(permission_receipt(dict(ret_code=0,data=dict(open_api_granted=False)))['status'],'unavailable_or_not_granted')
        self.assertEqual(permission_receipt(dict(ret_code=False,data=dict(open_api_granted=True)))['status'],'unavailable_or_not_granted')
    def test_four_requested_some_missing(self):
        r=snapshot_receipt(payload([snap()],skipped=[dict(code='US.SPY',reason='permission_denied')]),['DIA','SPY','QQQ','IWM'],O,C,A)
        self.assertEqual(r['returned'],1);self.assertEqual(r['counts']['missing'],2);self.assertEqual(r['benchmarks']['SPY'],'permission_denied');self.assertEqual(r['snapshot_recent'],1);self.assertEqual(r['independently_timed_bbo'],0)
    def test_duplicate_conflicts(self):
        r=snapshot_receipt(payload([snap(),snap('SPY'),snap('SPY')],skipped=[dict(code='US.DIA',reason='permission_denied')]),['DIA','SPY'],O,C,A)
        self.assertEqual(r['counts'],{'ambiguous':2})
    def test_bad_or_stale_fields(self):
        for field,value,reason in [('update_time',ms(A+timedelta(seconds=1)),'invalid_or_future_timestamp'),('update_time',ms(A-timedelta(seconds=31)),'stale_snapshot'),('data_date','2026-12-27','date_mismatch'),('ask_price',0,'invalid_spread'),('bid_price',501,'invalid_spread'),('bid_vol',0,'invalid_size'),('last_price',float('nan'),'invalid_last_price'),('suspension',True,'security_status_unverified')]:
            with self.subTest(field=field):
                row=snap();row[field]=value;r=snapshot_receipt(payload([row]),['DIA'],O,C,A);self.assertEqual(r['benchmarks']['DIA'],reason);self.assertEqual(r['snapshot_recent'],0)
    def test_afterhours_not_live(self):
        self.assertEqual(snapshot_receipt(payload([snap()]),['DIA'],O,C,C+timedelta(hours=1))['benchmarks']['DIA'],'outside_regular_session')
    def test_malformed_business_result(self):
        self.assertEqual(snapshot_receipt(dict(ret_code=-9),['DIA'],O,C,A)['status'],'unavailable')
        self.assertEqual(snapshot_receipt(payload([snap()],skipped='oops'),['DIA'],O,C,A)['status'],'malformed_skipped')
    def test_minute_boundary_hypotheses(self):
        r=minute_receipt(minute([price(O+i*timedelta(minutes=1)) for i in range(5)]),'DIA',O,C,A,T)
        self.assertEqual((r['open_label']['valid'],r['close_label']['valid']),(5,4));self.assertFalse(r['admitted_for_execution'])
    def test_missing_placeholder_duplicate_and_future(self):
        rows=[price(O),dict(time=ms(O+timedelta(minutes=1))),price(O+timedelta(minutes=2)),price(O+timedelta(minutes=2)),price(O+timedelta(minutes=6))]
        r=minute_receipt(minute(rows),'DIA',O,C,A,T)['open_label'];self.assertEqual(r['counts'],dict(valid=1,unpriced_placeholder=1,ambiguous=1,missing=2))
    def test_wrong_section_and_symbol(self):
        for section,symbol in [('US_AFTERHOURS','DIA'),('US_REGULAR','QQQ'),('DEFAULT','DIA')]:
            r=minute_receipt(minute([price(O)],section=section,symbol=symbol),'DIA',O,C,A,T);self.assertEqual(r['open_label']['valid'],0);self.assertEqual(r['unexpected_sections_or_points'],1)
    def test_invalid_minute_values(self):
        for row,reason in [(price(O,volume=0),'invalid_or_missing_volume'),(price(O,volume=True),'invalid_or_missing_volume'),(price(O,high=98),'invalid_ohlc'),(price(O,cur_price=0),'invalid_price')]:
            with self.subTest(reason=reason):self.assertEqual(minute_receipt(minute([row]),'DIA',O,C,A,T)['open_label']['counts'][reason],1)
        self.assertEqual(minute_receipt(minute([price(O)],None),'DIA',O,C,A,T)['open_label']['valid'],0)
    def test_reject_future_cutoff_and_naive(self):
        for t in (T+timedelta(minutes=1),T.replace(tzinfo=None),O-timedelta(minutes=1),T+timedelta(seconds=1)):
            with self.assertRaises(ValueError):minute_receipt(minute([]),'DIA',O,C,A,t)
    def test_empty_or_denied_never_profit(self):
        r=minute_receipt(dict(ret_code=-9),'DIA',O,C,A,T);self.assertEqual(r['status'],'unavailable');self.assertEqual(r['open_label']['counts'],{'missing':5});self.assertFalse(r['admitted_for_execution'])

    def test_complete_five_minute_aggregation_counts(self):
        r=minute_receipt(minute([price(O+i*timedelta(minutes=1)) for i in range(1,6)]),'DIA',O,C,A,T)
        self.assertEqual(r['open_label']['expected_five_minute_blocks'],1)
        self.assertEqual(r['open_label']['complete_five_minute_blocks'],0)
        self.assertEqual(r['close_label']['complete_five_minute_blocks'],1)
    def test_internal_snapshot_grouping_is_opt_in(self):
        normal=snapshot_receipt(payload([snap()]),['DIA'],O,C,A)
        self.assertNotIn('_symbol_statuses',normal)
        r=snapshot_receipt(payload([snap()]),['DIA'],O,C,A,internal_symbol_statuses=True)
        self.assertEqual(r['_symbol_statuses'], {'DIA':'recent_snapshot_unverified_bbo_age'})

if __name__=='__main__':unittest.main()
