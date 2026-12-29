import copy
import io
import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError

import bot2_tiingo_benchmark_pilot as p

NOW = datetime.fromisoformat('2026-12-29T14:15:25-05:00')
ANCHOR = datetime.fromisoformat('2026-12-29T09:33:00-05:00')


def row(dt, volume=100):
    return dict(date=dt.isoformat(), open=10, high=11, low=9, close=11, volume=volume)


def snap(s, dt, **kw):
    return dict(ticker=s, timestamp=dt.isoformat(), tngoLast=10, lqBidPrice=9, lqAskPrice=11, **kw)


class Response(io.BytesIO):
    status = 200
    def __init__(self, url, data):
        super().__init__(json.dumps(data).encode()); self.url = url
    def geturl(self): return self.url


class Open:
    def __init__(self, payloads):
        self.payloads = list(payloads); self.requests = []
    def open(self, req, timeout):
        self.requests.append(req)
        item = self.payloads.pop(0)
        if isinstance(item, Exception): raise item
        return Response(req.full_url, item)


class TiingoTests(unittest.TestCase):
    def test_auth_and_all_four(self):
        snaps = [snap(s, NOW-timedelta(seconds=2)) for s in p.SYMBOLS]
        bars = [row(p.START + i*p.MIN) for i in range(285)]
        o = Open([snaps, *[bars]*4]); sleeps=[]
        out = p.run('dummy-secret', clock=lambda: NOW, sleeper=sleeps.append, opener=o)
        self.assertEqual(out['status'], 'completed_diagnostic')
        self.assertEqual(out['request_count'], 5); self.assertTrue(out['protected_market_data_verified'])
        self.assertEqual(sleeps, [2]*4)
        self.assertEqual(out['snapshot']['derived_reference_fresh_at_request_start']['5'], 4)
        self.assertEqual(out['all_four_joint']['start_label']['strict_joint_valid'], 285)
        self.assertEqual(out['all_four_joint']['end_label']['strict_joint_valid'], 284)
        self.assertNotIn('dummy-secret', json.dumps(out)); self.assertNotIn('tngoLast', json.dumps(out))
        for req in o.requests:
            self.assertEqual(req.get_method(),'GET'); self.assertEqual(req.get_header('Authorization'),'Token dummy-secret')
            self.assertNotIn('dummy-secret',req.full_url); self.assertTrue(req.full_url.startswith(p.ROOT+'/'))
        self.assertIn('forceFill=false',o.requests[1].full_url)
        self.assertFalse(out['execution_eligible']); self.assertFalse(out['full_sip_equivalent'])
    def test_protected_endpoint_error_envelope(self):
        o=Open([{'message':'not a verified market data response'}]); out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=o)
        self.assertEqual(out['failure'],'snapshot_unexpected_shape_or_scope'); self.assertEqual(out['request_count'],1); self.assertFalse(out['protected_market_data_verified'])
    def test_empty_http200_is_not_access_proof(self):
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([[],[],[],[],[]]))
        self.assertEqual(out['request_count'],5); self.assertEqual(out['status'],'completed_diagnostic'); self.assertFalse(out['protected_market_data_verified'])
    def test_valid_reference_and_timestamp_must_be_same_row(self):
        a=snap('DIA',NOW+timedelta(seconds=10)); b=snap('SPY',NOW-timedelta(seconds=2)); b['tngoLast']=None
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([[a,b],[],[],[],[]]))
        self.assertFalse(out['protected_market_data_verified'])
    def test_actual_bars_can_verify_protected_data_after_empty_snapshot(self):
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([[],[row(p.START)],[],[],[]]))
        self.assertTrue(out['protected_market_data_verified'])
    def test_http_429_stops(self):
        e=HTTPError('https://api.tiingo.com/api/test/',429,'secret content',{},io.BytesIO(b'secret'))
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([e])); self.assertEqual(out['failure'],'http_429'); self.assertNotIn('secret',json.dumps(out)); self.assertEqual(out['request_count'],1)
    def test_missing_token_or_after_hours(self):
        o=Open([])
        self.assertEqual(p.run('',clock=lambda:NOW,opener=o)['request_count'],0)
        self.assertEqual(p.run('secret',clock=lambda:p.CLOSE,opener=o)['failure'],'outside_authorized_regular_session'); self.assertEqual(o.requests,[])
    def test_snapshot_missing_invalid_and_future(self):
        a=snap('DIA',NOW-timedelta(seconds=10)); b=snap('SPY', NOW+timedelta(seconds=2)); c=snap('QQQ',NOW-timedelta(seconds=5)); c['tngoLast']=None
        x=p.snapshot_counts([a,b,c],NOW,NOW+timedelta(seconds=1)); self.assertEqual(x['missing'],1); self.assertEqual(x['future_timestamp_count'],1); self.assertEqual(x['derived_reference_fresh_at_request_start'],{'5':0,'15':1,'30':1})
    def test_snapshot_reject_extra_duplicates(self):
        for payload in ([snap('AAPL',NOW)], [snap('DIA',NOW)]*2, {'ticker':'DIA'}):
            with self.assertRaises(p.Stop): p.snapshot_counts(payload,NOW,NOW)
    def test_bar_conventions_duplicate_zero_volume_nulls(self):
        r=[row(p.START),row(p.START+p.MIN,0),row(p.START+2*p.MIN,None),row(p.START+2*p.MIN),row(p.START+3*p.MIN)]
        x,_=p.bars_counts(r,ANCHOR)
        a=x['hypotheses']['start_label']; self.assertEqual((a['valid_ohlc'],a['valid_positive_volume_ohlcv'],a['duplicate_slots_excluded']), (2,1,1)); self.assertFalse(a['strict_last_completed'])
        b=x['hypotheses']['end_label']; self.assertEqual(b['valid_positive_volume_ohlcv'],1); self.assertTrue(b['strict_last_completed'])
    def test_volume_not_invented(self):
        r=row(p.START); del r['volume']; x,_=p.bars_counts([r],ANCHOR)
        a=x['hypotheses']['start_label']; self.assertEqual(a['valid_ohlc'],1); self.assertEqual(a['valid_positive_volume_ohlcv'],0); self.assertEqual(a['null_or_absent_volume'],1)
    def test_bad_ohlc_timestamp_after_anchor(self):
        r=row(p.START); r['high']=1; x,_=p.bars_counts([r,{'date':'bad'},row(p.START+4*p.MIN),row(p.START-p.MIN)],ANCHOR)
        self.assertEqual(x['invalid_timestamp_rows'],1); self.assertEqual(x['outside_regular_rows'],1); self.assertEqual(x['hypotheses']['start_label']['valid_ohlc'],0)
    def test_redirect_denied(self):
        self.assertIsNone(p.NoRedirect().redirect_request(None,None,302,'',{},'https://somewhere.example'))
        t=p.Transport('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([]))
        with self.assertRaises(p.Stop): t.get('unexpected','/trade')
        self.assertEqual(len(t.events),0)
    def test_nonfinite_and_duplicate_json_keys(self):
        with self.assertRaises(p.Stop): json.loads('{"x":1,"x":2}',object_pairs_hook=p.unique)
        with self.assertRaises(p.Stop): json.loads('{"x":NaN}',parse_constant=p.bad_constant)
    def test_canonical_snapshot_slash(self):
        self.assertTrue(p.routes()[0][1].startswith('/tiingo/equity/intraday/?tickers='))
    def test_exact_same_origin_slash_normalization(self):
        name,path=p.routes()[0]; route,_,query=path.partition('?'); alternate=route[:-1]+'?'+query
        e=HTTPError(p.ROOT+path,301,'move',{'Location':p.ROOT+alternate},io.BytesIO(b''))
        o=Open([e,[],[],[],[],[]]); sleeps=[]
        out=p.run('secret',clock=lambda:NOW,sleeper=sleeps.append,opener=o)
        self.assertEqual(out['request_count'],6); self.assertEqual(out['status'],'completed_diagnostic'); self.assertEqual(out['request_events'][0]['result'],'verified_slash_normalization'); self.assertEqual(o.requests[1].full_url,p.ROOT+alternate); self.assertEqual(sleeps,[2]*5)
    def test_cross_host_or_modified_query_not_allowed(self):
        _,path=p.routes()[0]; route,_,query=path.partition('?'); alternate=route[:-1]+'?'+query
        for loc in ('https://attacker.example'+alternate,p.ROOT+alternate+'&token=secret','http://api.tiingo.com'+alternate,p.ROOT+'/trade?'+query,'//api.tiingo.com'+alternate,p.ROOT+alternate+'#secret'):
            e=HTTPError(p.ROOT+path,301,'move',{'Location':loc},io.BytesIO(b'')); o=Open([e]); out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=o)
            self.assertEqual(out['request_count'],1); self.assertEqual(out['request_events'][0]['result'],'redirect_not_allowed'); self.assertNotIn('secret',json.dumps(out))
    def test_second_redirect_for_same_endpoint_stops(self):
        _,path=p.routes()[0]; route,_,query=path.partition('?'); alt=route[:-1]+'?'+query
        a=HTTPError(p.ROOT+path,301,'move',{'Location':alt},io.BytesIO(b'')); b=HTTPError(p.ROOT+alt,301,'move',{'Location':path},io.BytesIO(b''))
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([a,b])); self.assertEqual(out['request_count'],2); self.assertEqual(out['request_events'][-1]['result'],'redirect_limit_reached')
    def test_ten_total_max(self):
        responses=[]
        for name,path in p.routes():
            route,_,query=path.partition('?'); alt=(route[:-1] if route.endswith('/') else route+'/')+'?'+query
            responses += [HTTPError(p.ROOT+path,308,'move',{'Location':alt},io.BytesIO(b'')), []]
        o=Open(responses);out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=o)
        self.assertEqual(out['request_count'],10); self.assertEqual(out['status'],'completed_diagnostic'); self.assertEqual(len(o.requests),10)
    def test_partial_bar_error_stops(self):
        bad=HTTPError('https://api.tiingo.com/',403,'do not log',{},io.BytesIO(b''))
        out=p.run('secret',clock=lambda:NOW,sleeper=lambda _:None,opener=Open([[],[],bad]))
        self.assertEqual(out['request_count'],3); self.assertEqual(out['failure'],'http_403'); self.assertEqual(set(out['bars']),{'DIA'}); self.assertEqual(out['all_four_joint'],{})

if __name__ == '__main__': unittest.main()
