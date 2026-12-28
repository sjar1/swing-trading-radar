import unittest
from unittest.mock import Mock
from copy import deepcopy
from test_bot2_expansion import T,M,bar
import bot2_gap_retry as r

class GapRetry(unittest.TestCase):
    def inputs(self):
        names=['ABC','DEF','GHI','JKL']; cohort=['ABC','DEF']
        minute={s:{T+i*M:bar() for i in range(25)} for s in names+list(r.P)}
        minute['DIA'].pop(T+24*M);minute['DIA'].pop(T+9*M);minute['ABC'].pop(T)
        return names,cohort,minute
    def test_consistent_recovery_and_no_mutation(self):
        n,c,m=self.inputs();before=deepcopy(m)
        def get(start,end,feed,names):
            self.assertEqual((start,end,feed),(T,T+24*M,'iex'))
            self.assertEqual(len(names),1);return {names[0]:{T+i*M:bar() for i in range(25)}}
        z=r.retry(n,c,m,T,T+24*M,'iex',get)
        self.assertEqual(m,before);self.assertEqual(z['requests'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_endpoint_recovery'],2)
        self.assertEqual(z['groups']['quality_cohort']['counts']['consistent_late_recovery'],1)
    def test_inconsistent_no_recovery(self):
        n,c,m=self.inputs()
        def get(start,end,feed,names):
            rows={T+i*M:bar() for i in range(25)}
            rows[T+M]=bar(v=500)
            return {names[0]:rows}
        z=r.retry(n,c,m,T,T+24*M,'iex',get)
        self.assertEqual(z['benchmarks']['DIA']['valid_retry_for_gap'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_endpoint_recovery'],0)
    def test_missing_remains_missing(self):
        n,c,m=self.inputs();z=r.retry(n,c,m,T,T+24*M,'iex',lambda a,b,f,sy:{sy[0]:m[sy[0]]})
        self.assertEqual(z['benchmarks']['DIA']['still_missing_or_invalid'],2)
        self.assertEqual(z['benchmarks']['DIA']['consistent_late_recovery'],0)
    def test_request_cap_and_budget(self):
        names=['A','B','C','D','E','F','G','H']; cohort=names[:4]
        m={s:{} for s in names+list(r.P)}
        get=lambda a,b,f,sy:{sy[0]:{}}
        z=r.retry(names,cohort,m,T,T+24*M,'iex',get)
        self.assertEqual(z['requests'],10)
        times=iter([0,36]+[36]*12)
        z=r.retry(names,cohort,m,T,T+24*M,'iex',get,lambda:next(times))
        self.assertEqual(z['requests'],0)
    def test_bad_response_and_provider_error_not_coverage(self):
        n,c,m=self.inputs()
        z=r.retry(n,c,m,T,T+24*M,'iex',lambda *a:{'UNKNOWN':{}})
        self.assertEqual(z['benchmarks']['DIA']['status'],'unavailable')
        self.assertEqual(z['groups']['quality_cohort']['statuses']['request_unavailable'],1)
    def test_direct_minute_single_page(self):
        from unittest.mock import patch
        with patch.object(r.time,'sleep'),patch.object(r.x.r,'api',return_value={'bars':{},'next_page_token':'unsafe'}) as get:
            with self.assertRaises(ValueError):
                r.direct_minute(T,T+24*M,'iex',['DIA'])
            get.assert_called_once()
            self.assertIn('symbols=DIA',get.call_args.args[1])
            self.assertIn('feed=iex',get.call_args.args[1])


class DiaPaths(unittest.TestCase):
    def fixture(self):
        from test_bot2_expansion import frozen
        f=frozen();f['prior'].sort()
        end=T+54*M
        iex={s:{T+i*M:bar(c=10.1+i*.001,o=10.1+i*.001) for i in range(55)} for s in r.P}
        sip=deepcopy(iex)
        # Remove only DIA: missing in 3 aligned decision pairs.
        for i in (9,24,39):iex['DIA'].pop(T+i*M)
        return f,iex,sip,end

    def trade(self,minute,i,conditions,tape='B'):
        return dict(t=(T+minute*M).isoformat(),i=i,x='V',z=tape,c=conditions,p=10.1,s=100)

    def test_dia_trade_census_and_excluded_vs_unknown(self):
        rows={T:bar()};trades=[self.trade(0,1,[' ']),self.trade(1,2,[' ','I']),
                              self.trade(2,3,['?']),self.trade(3,4,['F']),self.trade(5,5,[' '])]
        z=r.dia_trade_census(trades,rows,T,T+4*M)
        self.assertEqual(z['valid_bar_minutes'],{'known_price_updating_trade':1})
        self.assertEqual(z['missing_bar_minutes'],dict(only_price_excluded_trades=1,condition_unknown=1,
                                                       known_price_updating_trade=1,no_reported_trade=1))
        self.assertEqual(z['trades'],4)  # inclusive right boundary dropped
        self.assertEqual(r.dia_trade_class(self.trade(1,2,['@'],'C')),'price_updating')
        self.assertEqual(r.dia_trade_class(self.trade(1,2,['B'],'C')),'price_updating')
        self.assertEqual(r.dia_trade_class(self.trade(1,2,['B'],'B')),'price_excluded')
        with self.assertRaises(ValueError):r.dia_trade_census([trades[0],trades[0]],rows,T,T+4*M)

    def test_alternate_bars_conflict_never_recovery(self):
        a={T:bar()};b={T:bar(),T+M:bar()}
        self.assertEqual(r.dia_compare_bars(a,b,T,T+M)['consistent_recovery'],1)
        b[T]=bar(v=7)
        self.assertEqual(r.dia_compare_bars(a,b,T,T+M)['consistent_recovery'],0)
        self.assertEqual(r.dia_compare_bars(a,{},T,T+M)['consistent_recovery'],0)

    def test_quote_fresh_prior_last_not_cherry_picked(self):
        def q(t,b=100,a=100.01):return {'t':t.isoformat(),'bp':b,'ap':a,'bs':100,'as':100}
        self.assertIsNotNone(r.dia_quote_mid([q(T-M/60)],T)[0])
        self.assertEqual(r.dia_quote_mid([q(T)],T),(None,'no_prior_quote'))
        self.assertEqual(r.dia_quote_mid([q(T-2*M/60),q(T-M/60,101,100)],T),(None,'invalid_quote'))
        self.assertEqual(r.dia_quote_mid([q(T-M/60),q(T-M/60,101,101.01)],T),(None,'ambiguous_latest_quote'))
        self.assertEqual(r.dia_quote_mid([q(T-M/60,100,101)],T),(None,'wide_quote'))
        with self.assertRaises(ValueError):r.dia_quote_mid([q(T+M/60)],T)

    def test_dia_paths_integration_counts_and_no_raw(self):
        from urllib.parse import urlsplit,parse_qs
        import json
        f,iex,sip,end=self.fixture();original=deepcopy(iex);calls=[]
        def get(path):
            s=urlsplit(path);q=parse_qs(s.query);calls.append(s.path)
            self.assertEqual(q['feed'],['iex'])
            if s.path.endswith('/bars'):
                return {'symbol':'DIA','bars':[dict(b,t=t.isoformat()) for t,b in sip['DIA'].items()]}
            if s.path.endswith('/trades'):
                return {'trades':{'DIA':[self.trade(9,1,['I']),self.trade(24,2,[' '])]}}
            stamp=r.x.parse(q['end'][0]);mid=100+(stamp-T)/M*.01
            return {'symbol':'DIA','quotes':[dict(t=(stamp-M/60).isoformat(),bp=mid-.005,ap=mid+.005,bs=10,**{'as':10})]}
        z=r.dia_paths(f,iex,sip,end,get,lambda:0)
        self.assertEqual(z['alternate_bars']['consistent_recovery'],3)
        self.assertEqual(z['trade_census']['missing_bar_minutes'],{'only_price_excluded_trades':1,'known_price_updating_trade':1,'no_reported_trade':1})
        self.assertEqual(z['sampled_decisions'],7)
        self.assertEqual(z['quote_comparison']['iex_pair_missing']['quote_pair_fresh'],3)
        self.assertEqual(z['quote_comparison']['iex_pair_missing']['sip_sign_agree'],3)
        self.assertEqual(z['quote_comparison']['iex_pair_missing']['dia_only_context_headroom'],3)
        self.assertLessEqual(z['requests'],20);self.assertEqual(len(calls),z['requests']);self.assertEqual(iex,original)
        self.assertNotIn('"bp"',json.dumps(z));self.assertNotIn('"ap"',json.dumps(z))

    def test_pagination_budget_and_errors_fail_closed(self):
        f,iex,sip,end=self.fixture();calls=[]
        def get(path):
            calls.append(path)
            if '/trades' in path:return {'trades':{},'next_page_token':str(len(calls))}
            return {'symbol':'DIA','next_page_token':'oops','bars':[],'quotes':[]}
        z=r.dia_paths(f,iex,sip,end,get,lambda:0)
        self.assertEqual(z['trade_census']['status'],'unavailable');self.assertEqual(z['trade_census']['pages'],3)
        self.assertEqual(z['alternate_bars']['status'],'unavailable')
        self.assertEqual(sum(z['quote_endpoint_status'].values()),z['quote_endpoints'])
        self.assertLessEqual(z['requests'],20)
        times=iter([0]+[100]*25);z=r.dia_paths(f,iex,sip,end,get,lambda:next(times))
        self.assertEqual(z['requests'],0);self.assertEqual(z['trade_census']['status'],'unavailable')

    def test_full_session_sampling_limit_and_outcome_independent(self):
        f,iex,sip,end=self.fixture();n,picked=r.dia_quote_plan(f,T+389*M)
        self.assertEqual(n,64);self.assertEqual(len(picked),8)
        self.assertGreaterEqual(picked[0],T+25*M);self.assertLess(picked[-1],r.x.parse(f['window']['entry_end']))


class PeerQuoteCapture(unittest.TestCase):
    def frozen(self):
        from test_bot2_expansion import frozen
        f=frozen();f['prior'].sort();return f

    def test_fixed_full_population_and_bounded_time_plan(self):
        f=self.frozen();n,decisions,stamps,batches=r.peer_quote_plan(f,T+94*M)
        self.assertEqual((n,len(decisions),len(stamps),len(batches)),(15,3,6,6))
        self.assertEqual(decisions,[T+25*M,T+60*M,T+95*M])
        self.assertEqual(set().union(*map(set,batches)),set(f['volumes'])|{'DIA'})
        self.assertEqual(sum(map(len,batches)),501);self.assertLessEqual(max(map(len,batches)),100)
        self.assertLessEqual(len(stamps)*len(batches),r.PEER_QUOTE_REQUEST_CAP)
        # Roster ordering and all historical values cannot change the time plan.
        f['volumes']=dict(reversed(list(f['volumes'].items())))
        self.assertEqual(r.peer_quote_plan(f,T+94*M),(n,decisions,stamps,batches))

    def test_full_pagination_and_latest_quote_statuses(self):
        from urllib.parse import urlsplit,parse_qs
        from test_bot2_expansion import SYM
        calls=[];first=True
        def get(path):
            nonlocal first
            url=urlsplit(path);q=parse_qs(url.query);calls.append(path)
            self.assertEqual(url.path,'/v2/stocks/quotes');self.assertEqual(q['feed'],['iex']);self.assertEqual(q['asof'],['-'])
            t=r.x.parse(q['end'][0]);names=q['symbols'][0].split(',')
            self.assertEqual(t-r.x.parse(q['start'][0]),5*M/60)
            def item(bid=10,ask=10.01,stamp=t-M/60):return {'t':stamp.isoformat(),'bp':bid,'ap':ask,'bs':20,'as':20}
            rows={s:[item()] for s in names}
            if SYM[0] in names:rows.pop(SYM[0])
            if SYM[1] in names:rows[SYM[1]].append(item(10.01,10.02))
            if SYM[2] in names:rows[SYM[2]].append(item(11,10,stamp=t-M/120))
            if first:
                first=False;return {'quotes':{'DIA':rows['DIA']},'next_page_token':'page2'}
            if 'page_token' in q:rows.pop('DIA',None)
            return {'quotes':rows,'next_page_token':None}
        z,decisions,bands,states=r.peer_quote_capture(self.frozen(),T+24*M,get,clock=lambda:0,pause=lambda _:None)
        self.assertEqual((z['requests'],z['complete_batches'],z['planned_batches']),(13,12,12))
        self.assertEqual(z['expected_symbol_endpoints'],1002);self.assertEqual(z['endpoint_status']['fresh'],996)
        self.assertEqual(z['endpoint_status']['no_prior_quote'],2);self.assertEqual(z['endpoint_status']['ambiguous_latest_quote'],2)
        self.assertEqual(z['endpoint_status']['invalid_quote'],2);self.assertEqual(len(decisions),1)
        for stamp in states:
            self.assertEqual(states[stamp][SYM[0]],'no_prior_quote');self.assertNotIn(SYM[0],bands[stamp]);self.assertIn('DIA',bands[stamp])
        self.assertNotIn(SYM[0],str(z));self.assertNotIn('page2',str(z));self.assertNotIn('bp',str(z))

    def test_incomplete_batch_discards_partial_rows(self):
        from urllib.parse import parse_qs,urlsplit
        calls=[]
        def get(path):
            calls.append(path);q=parse_qs(urlsplit(path).query);stamp=r.x.parse(q['end'][0]);s=q['symbols'][0].split(',')[0]
            return {'quotes':{s:[{'t':(stamp-M/60).isoformat(),'bp':10,'ap':10.01,'bs':10,'as':10}]},'next_page_token':'same'}
        z,_,bands,states=r.peer_quote_capture(self.frozen(),T+24*M,get,clock=lambda:0,pause=lambda _:None,max_requests=1)
        self.assertEqual(z['requests'],1);self.assertEqual(z['complete_batches'],0);self.assertEqual(z['stop'],'request_cap')
        self.assertEqual(z['endpoint_status']['incomplete_batch'],84);self.assertEqual(z['endpoint_status']['not_requested'],918)
        self.assertFalse(any(bands.values()))
        z,_,bands,_=r.peer_quote_capture(self.frozen(),T+24*M,get,clock=lambda:0,pause=lambda _:None)
        self.assertEqual(z['requests'],2);self.assertEqual(z['stop'],'provider_or_validation_error');self.assertFalse(any(bands.values()))

    def test_provider_rate_limit_and_time_budget_stop_without_retry(self):
        from urllib.error import HTTPError
        get=Mock(side_effect=HTTPError('https://example.invalid',429,'limit',None,None))
        z,_,bands,_=r.peer_quote_capture(self.frozen(),T+24*M,get,clock=lambda:0,pause=lambda _:None)
        get.assert_called_once();self.assertEqual(z['stop'],'provider_http_error');self.assertFalse(any(bands.values()))
        get.reset_mock();z,_,bands,_=r.peer_quote_capture(self.frozen(),T+24*M,get,clock=lambda:0,pause=lambda _:None,wall_seconds=10)
        get.assert_not_called();self.assertEqual(z['stop'],'time_cap');self.assertEqual(z['endpoint_status'],{'not_requested':1002})

    def test_foreign_or_malformed_payload_is_not_no_quote(self):
        for payload in ({'quotes':{'FOREIGN':[]},'next_page_token':None},{'quotes':{}},{'quotes':{'DIA':[{'t':(T+100*M).isoformat()}]},'next_page_token':None}):
            with self.subTest(payload=payload):
                z,_,bands,_=r.peer_quote_capture(self.frozen(),T+24*M,lambda _:payload,clock=lambda:0,pause=lambda _:None)
                self.assertEqual(z['stop'],'provider_or_validation_error');self.assertEqual(z['complete_batches'],0);self.assertFalse(any(bands.values()))
                self.assertNotIn('no_prior_quote',z['endpoint_status'])
