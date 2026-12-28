import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
import os
import bot2_data_capture as a
from test_bot2_expansion import T,M,SYM,bar,frozen


class DataCapture(unittest.TestCase):
    def setUp(self):
        # All capture fixture tests are network-free, including targeted retries.
        patcher=patch.object(a.gap_retry,'direct_minute',side_effect=lambda start,end,feed,names:{s:{} for s in names})
        patcher.start();self.addCleanup(patcher.stop)
        dia=patch.object(a.gap_retry,'dia_paths',return_value={'status':'diagnostic'})
        self.dia=dia.start();self.addCleanup(dia.stop)
        original=a.gap_retry.peer_quote_capture
        def no_peer_network(f,cutoff,get):
            # Real deterministic plan, zero authorized requests in fixture.
            return original(f,cutoff,get,clock=lambda:0,pause=lambda _:None,max_requests=0)
        peer=patch.object(a.gap_retry,'peer_quote_capture',side_effect=no_peer_network)
        self.peer=peer.start();self.addCleanup(peer.stop)

    def test_real_coverage_count(self):
        history={'X':[[1]*78 for _ in range(14)]}
        history['X'][0][4]=None
        v=a.prior_quality(history,['X'],[4,5])
        self.assertEqual(v['checks'],2)
        self.assertEqual(v['support'],{'14':1,'13':2,'12':2,'10':2})

    def test_cutoff_no_recent_sip(self):
        f=frozen()
        f['prior'].sort()
        self.assertIsNone(a.matched_cutoff(f,T+44*M))
        self.assertEqual(a.matched_cutoff(f,T+45*M),T+24*M)

    def test_bounds(self):
        f=frozen()
        f['prior'].sort()
        f['frozen_at']=(T+M).isoformat()
        with self.assertRaisesRegex(ValueError,'snapshot'):
            a.validate(f)

    def test_feed_data_agreement(self):
        names=['ABC']; keys=names+list(a.P)
        minute={s:{T+i*M:bar(v=100) for i in range(25)} for s in keys}
        native={s:{T+i*5*M:bar(v=500) for i in range(5)} for s in keys}
        minute['ABC'].pop(T)
        native['ABC'][T+5*M]=bar(v=501)
        native['ABC'].pop(T+10*M)
        result=a.data_quality(names,minute,native,T,T+24*M)
        self.assertEqual(result['blocks'],dict(native_only=1,conflict=1,
            missing_native_complete_minute=1,agreement=2))
        self.assertEqual(result['valid_minutes'],24)

    def test_no_broker_api(self):
        with self.assertRaisesRegex(ValueError,'Forbidden'):
            a.data_get_guard(a.x.e.PAPER,'/v2/orders')
        with self.assertRaisesRegex(ValueError,'Forbidden'):
            a.data_get_guard(a.x.e.DATA,'/v2/orders')
        with patch.object(a.x.e,'api',return_value={'bars':{}}):
            self.assertEqual(a.data_get_guard(a.x.e.DATA,'/v2/stocks/bars?symbols=ABC'),{'bars':{}})

    def test_receipt_ages_and_categories(self):
        from urllib.parse import parse_qs,urlsplit
        names=['X'+str(i) for i in range(101)]
        now=T+M;seen=[]
        def fake(path):
            batch=parse_qs(urlsplit(path).query)['symbols'][0].split(',')
            seen.append(batch)
            stamp=now if len(seen)==1 else now+M
            valid=dict(t=stamp.isoformat(),bp=1,ap=1.01,bs=1,**{'as':1})
            rows={s:valid for s in (names[2],names[0],names[-1]) if s in batch}
            if names[1] in batch:rows[names[1]]=dict(valid,bp=2,ap=1)
            return {'quotes':rows}
        times=iter([now,now,now+M/60,now+M,now+M+M/60,now+M+M/60])
        with patch.object(a.x.r,'historical_get',side_effect=fake):
            r=a.quote_snapshot(names,[names[0],names[-1]],lambda:next(times))
        self.assertEqual(len(seen),2)
        self.assertEqual(set(seen[-1]),{names[0],names[-1]})
        self.assertEqual(r['quality_cohort']['within_2s'],2)
        self.assertEqual(r['universe']['counts']['invalid'],1)
        self.assertEqual(r['universe']['counts']['missing'],97)
        self.assertEqual(r['universe']['within_2s'],3)
        self.assertEqual(r['common_cutoff']['groups']['universe']['within_2s'],2)

    def test_quote_priority_504_and_missing_never_fresh(self):
        from urllib.parse import parse_qs,urlsplit
        names=['X'+str(i) for i in range(500)]+list(a.P);seen=[]
        def fake(path):
            batch=parse_qs(urlsplit(path).query)['symbols'][0].split(',')
            seen.append(batch)
            if len(seen)==6:raise TimeoutError()
            return {'quotes':{}}
        with patch.object(a.x.r,'historical_get',side_effect=fake):
            r=a.quote_snapshot(names,names[:26],lambda:T)
        self.assertEqual(len(seen),6)
        self.assertEqual(set(seen[-1]),set(names[:26])|set(a.P))
        self.assertEqual(sum(map(len,seen)),504)
        self.assertEqual(len(set(sum(seen,[]))),504)
        self.assertEqual(r['common_cutoff']['groups']['quality_cohort']['counts'],{'request_error':26})

    def test_common_cutoff_does_not_promote_future_quote(self):
        valid=dict(t=(T+M/60).isoformat(),bp=1,ap=1.01,bs=1,**{'as':1})
        times=iter([T,T,T,T+M])
        with patch.object(a.x.r,'historical_get',return_value={'quotes':{'X':valid}}):
            r=a.quote_snapshot(['X'],['X'],lambda:next(times))
        self.assertEqual(r['common_cutoff']['groups']['quality_cohort']['counts'],{'future':1})
        times=iter([T,T,T+M,T])
        with patch.object(a.x.r,'historical_get',return_value={'quotes':{'X':valid}}):
            r=a.quote_snapshot(['X'],['X'],lambda:next(times))
        self.assertEqual(r['common_cutoff']['status'],'unavailable')
        self.assertIsNone(r['common_cutoff']['groups'])

    def test_waiting_still_captures_live_quotes(self):
        f=frozen();f['prior'].sort()
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a,'quote_snapshot',return_value={'ok':True}) as live,patch.object(a.bridge,'five',side_effect=AssertionError('no delayed data yet')):
                result=a.capture(f,T+10*M,Path(tmp))
                self.assertEqual(result['status'],'waiting_for_matched_feed')
                self.assertEqual(result['latest_iex_quotes']['status'],'ok')
                self.assertTrue(live.called)
                self.assertEqual(result['feeds'],{})
                self.assertTrue((Path(tmp)/'iex-latest.json').exists())

    def test_gap_selection(self):
        minute={'ABC':{T:bar()},'DEF':{T:bar()}}
        native={'ABC':{T:bar(v=500)},'DEF':{}}
        self.assertEqual(a.gap_sample(['ABC','DEF'],minute,native,T,T+4*M),[('ABC',T+4*M)])

    def test_trade_gap_end_and_truncation(self):
        row=dict(t=(T+M).isoformat(),p=10,s=1)
        with patch.object(a.x.r,'historical_get',return_value={'trades':{'ABC':[row]}}):
            self.assertEqual(a.trade_gap_status('ABC',T),'no_reported_trade')
        row['t']=T.isoformat()
        with patch.object(a.x.r,'historical_get',return_value={'trades':{'ABC':[row]}}):
            self.assertEqual(a.trade_gap_status('ABC',T),'reported_trade')
        with patch.object(a.x.r,'historical_get',return_value={'trades':{},'next_page_token':'a'}):
            self.assertEqual(a.trade_gap_status('ABC',T),'truncated')

    def test_benchmark_gap_bounded_and_latest(self):
        minute={s:{T+i*M:bar() for i in range(25)} for s in a.P}
        native={s:{T+i*5*M:bar(v=500) for i in range(5)} for s in a.P}
        minute['DIA'].pop(T+24*M); minute['DIA'].pop(T+9*M)
        minute['SPY'][T+23*M]=bar(v=0)
        with patch.object(a,'trade_gap_status',return_value='no_reported_trade') as probe:
            r=a.benchmark_gap_audit(minute,native,T,T+24*M)
        self.assertEqual(r['benchmarks']['DIA']['absent'],2)
        self.assertEqual(r['benchmarks']['SPY']['invalid'],1)
        self.assertEqual(r['benchmarks']['QQQ']['sampled'],0)
        self.assertEqual(r['benchmarks']['DIA']['native_available'],True)
        self.assertEqual(probe.call_count,2)
        probe.assert_any_call('DIA',T+24*M)
        probe.assert_any_call('SPY',T+23*M)

    def test_benchmark_gap_no_recent_window(self):
        with self.assertRaises(ValueError):
            a.benchmark_gap_audit({}, {}, T, T+10*M)

    def test_data_guard_exact_routes(self):
        with patch.object(a.x.e,'api',return_value={}) as api:
            for path in ('/v2/stocks/ABC/orders?path=/bars?',
                         '//example.com/v2/stocks/bars?symbols=ABC',
                         '/v2/stocks/bars/extra?symbols=ABC','/v2/stocks/bars?x=1#fragment',
                         '/v2/stocks/ABC/bars?feed=iex'):
                with self.assertRaisesRegex(ValueError,'Forbidden'):
                    a.data_get_guard(a.x.e.DATA,path)
            self.assertEqual(api.call_count,0)
            for path in ('/v2/stocks/bars?symbols=ABC','/v2/stocks/ABC/quotes?start=x',
                         '/v2/stocks/quotes/latest?symbols=ABC','/v2/stocks/trades?symbols=ABC',
                         '/v2/stocks/DIA/bars?feed=iex'):
                a.data_get_guard(a.x.e.DATA,path)
            self.assertEqual(api.call_count,5)

    def test_peer_quote_guard_exact_read_only_route_and_five_seconds(self):
        from urllib.parse import urlencode
        params=dict(symbols='ABC,DEF',start=(T-5*M/60).isoformat(),end=T.isoformat(),feed='iex',sort='asc',limit=10000,asof='-')
        path='/v2/stocks/quotes?'+urlencode(params)
        with patch.object(a.x.e,'api',return_value={}) as api,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            for changes in ({'feed':'sip'},{'symbols':'ABC,ABC'},{'symbols':'ABC/DEF'},{'start':(T-M).isoformat()},{'limit':10001},{'asof':'today'},{'page_token':''},{'oops':'x'}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):a.peer_quote_get('/v2/stocks/quotes?'+urlencode(dict(params,**changes)))
            for invalid in ('/v2/stocks/ABC/quotes?'+urlencode(params),'//example.invalid'+path,path+'#fragment',path+'&feed=iex'):
                with self.assertRaises(ValueError):a.peer_quote_get(invalid)
            api.assert_not_called();a.peer_quote_get(path);api.assert_called_once_with(a.x.e.DATA,path)
        with patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'1'}),patch.object(a.x.e,'api') as api:
            with self.assertRaises(ValueError):a.peer_quote_get(path)
            api.assert_not_called()

    def test_repeat_missing_changed_and_identical(self):
        start=T;end=T+5*M
        first={'ABC':{T:bar(),T+M:bar(),T+2*M:bar(),T+4*M:bar(v=0)}}
        second={'ABC':{T:bar(),T+M:bar(v=2),T+3*M:bar()}}
        r=a.repeated_rows(['ABC'],first,second,start,end,M)
        self.assertEqual(r['expected'],6)
        self.assertEqual(r['counts'],dict(identical_valid=1,revised_valid=1,lost=1,
                                        recovered=1,invalid_either=1,both_absent=1))

    def test_same_window_repeat_bounds_and_feed(self):
        names=['ABC']; all_names=names+list(a.P)
        minbars={s:{T:bar()} for s in all_names}
        native={s:{T:bar()} for s in all_names}
        with patch.object(a.x,'minutes',return_value=minbars) as m,patch.object(a.bridge,'five',return_value=native) as n:
            r=a.same_window_repeat(names,minbars,native,T,T+4*M,'sip')
            m.assert_called_once_with(T,T+4*M,'sip',all_names)
            n.assert_called_once_with(all_names,T,T+4*M,'sip')
        self.assertEqual(r['groups']['quality_cohort']['minute']['counts'],
                         dict(identical_valid=1,both_absent=4))
        self.assertEqual(r['groups']['benchmarks']['native']['expected'],4)
        with self.assertRaises(ValueError):
            a.same_window_repeat(list(a.P),minbars,native,T,T+4*M,'iex')

    def test_repeat_out_of_window_or_missing_symbol(self):
        with self.assertRaises(ValueError):
            a.repeated_rows(['ABC'],{'ABC':{}},{},T,T,M)
        with self.assertRaises(ValueError):
            a.repeated_rows(['ABC'],{'ABC':{T+M:bar()}},{'ABC':{}},T,T,M)

    def test_matched_capture_integrates_repeat_and_benchmark_diagnostics(self):
        f=frozen(); f['prior'].sort()
        def minutes(start,end,feed,names):
            result={s:{start+i*M:bar(v=100) for i in range(25)} for s in names}
            if feed=='iex':
                result['DIA'].pop(end)
            return result
        def native(names,start,end,feed):
            return {s:{start+i*5*M:bar(v=500) for i in range(5)} for s in names}
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a.x,'history',side_effect=lambda names,opens,feed:{s:f['volumes'][s] for s in names}) as history,patch.object(a.x,'minutes',side_effect=minutes) as m,patch.object(a.bridge,'five',side_effect=native),patch.object(a,'quote_snapshot',return_value={}),patch.object(a,'quote_quality',return_value={}),patch.object(a,'trade_gap_status',return_value='no_reported_trade') as trade,patch.object(a.gap_retry,'direct_minute',side_effect=lambda start,end,feed,names:{s:{start+i*M:bar(v=100) for i in range(25)} for s in names}) as retry:
                report=a.capture(f,T+45*M,Path(tmp))
        self.assertEqual(report['orders_submitted'],0)
        self.assertEqual(report['status'],'partial')
        self.dia.assert_called_once()
        _,iex,sip,through=self.dia.call_args.args
        self.assertNotIn(through,iex['DIA']);self.assertIn(through,sip['DIA'])
        self.assertEqual(report['dia_recovery_paths']['data']['status'],'diagnostic')
        self.assertEqual(m.call_count,4)
        history.assert_called_once_with(a.cohort.rank(f),[a.x.parse(t) for t in f['prior']],'sip')
        self.assertEqual(report['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']['slot_support']['14'],26*78)
        self.assertEqual(report['peer_breadth_matched']['data']['entry_boundaries'],1)
        self.assertEqual(report['peer_range_recovery']['status'],'ok')
        self.assertEqual(report['peer_range_recovery']['data']['entry_boundaries'],1)
        self.assertEqual(report['peer_quote_recovery']['status'],'ok')
        self.assertEqual(report['peer_quote_recovery']['data']['capture']['requests'],0)
        self.assertEqual(report['peer_quote_recovery']['data']['group_endpoint_status']['universe'],{'not_requested':1000})
        self.assertEqual(report['peer_breadth_matched']['data']['directional_risk_version'],1)
        group=report['peer_breadth_matched']['data']['groups']['universe']
        self.assertEqual(group['directional_risk']['60']['iex_native_bounds']['cells']['ref_fail_proxy_fail'],500)
        self.assertEqual(sum(group['sole_peer_headroom']['60']['cells'].values()),0)  # DIA still missing

        self.assertEqual(set(report['feeds']),{'iex','sip'})
        q=report['feeds']['iex']['quality']
        self.assertEqual(q['benchmark_gap_audit']['benchmarks']['DIA']['trade_status'],'no_reported_trade')
        trade.assert_called_once_with('DIA',T+24*M)
        retry.assert_called_once_with(T,T+24*M,'iex',['DIA'])
        self.assertEqual(q['single_symbol_gap_retry']['data']['benchmarks']['DIA']['consistent_endpoint_recovery'],1)
        self.assertEqual(q['proxy_minutes']['DIA'],24)
        self.assertEqual(q['same_window_repeat']['status'],'ok')
        self.assertEqual(q['same_window_repeat']['data']['groups']['benchmarks']['minute']['counts'],
                         dict(identical_valid=99,both_absent=1))
        self.assertEqual(report['feeds']['sip']['quality']['same_window_repeat']['status'],'ok')
        self.assertEqual(report['raw_retention'],'temporary_runner_only')
        audit=q['entry_window_audit']['data']
        self.assertEqual(audit['snapshot_id'],report['snapshot_id'])
        self.assertEqual(report['snapshot_id'],a.confidence.snapshot_id(f))
        self.assertEqual(audit['entry_decisions'],1)
        self.assertEqual(audit['benchmark_windows']['only_dia_missing'],1)
        self.assertEqual(audit['benchmark_windows']['only_dia_missing_native_pair_available'],1)
        self.assertEqual(audit['groups']['universe']['strict_prequote_complete'],0)
        self.assertEqual(audit['groups']['quality_cohort']['only_dia_gap_native_pair_headroom'],26)
        self.assertEqual(report['feeds']['sip']['quality']['entry_window_audit']['data']['groups']['quality_cohort']['prior_unavailable'],26)

    def test_confidence_capture_public_aggregate_only(self):
        f=frozen(); f['prior'].sort()
        def minutes(start,end,feed,names):
            return {s:{start+i*M:bar(v=100) for i in range(35)} for s in names}
        def native(names,start,end,feed):
            return {s:{start+i*5*M:bar(v=500) for i in range(7)} for s in names}
        def quotes(names,stamps,feed,records):
            for stamp in stamps:
                for s in SYM[:2]:
                    q=dict(t=(stamp-M/60).isoformat(),bp=10,ap=10.01,bs=1,**{'as':1})
                    records[s+'/'+stamp.isoformat()]=[q,None,'no_valid_update']
            return {}
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a.x,'history',side_effect=lambda names,opens,feed:{s:f['volumes'][s] for s in names}),patch.object(a.x,'minutes',side_effect=minutes),patch.object(a.bridge,'five',side_effect=native),patch.object(a,'quote_snapshot',return_value={}),patch.object(a,'quote_quality',side_effect=quotes):
                report=a.capture(f,T+55*M,Path(tmp))
        self.assertEqual(report['orders_submitted'],0)
        for feed,count in [('iex',2),('sip',0)]:
            shadow=report['feeds'][feed]['quality']['confidence_shadow']
            self.assertEqual(shadow['status'],'ok')
            data=shadow['data']['decisions'][0]
            self.assertEqual(data['groups']['universe']['complete'],count)
            self.assertEqual(data['groups']['quality_cohort']['known_quote'],2)
            self.assertNotIn(SYM[0],str(shadow))
            self.assertNotIn('10.01',str(shadow))

    def test_strategy_quote_closed_capture_aggregate_only(self):
        from test_bot2_confidence_experiment import sample
        f,m,n,quotes,feed,through=sample()
        def read(get,symbol,stamp,feed):
            return tuple(quotes[symbol+'/'+stamp.isoformat()])
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a.x,'minutes',return_value=m),patch.object(a.bridge,'five',return_value=n),patch.object(a,'quote_quality',return_value={}),patch.object(a,'trade_gap_status',return_value='no_reported_trade'),patch.object(a.x,'history',return_value=f['volumes']),patch.object(a.strategy_quotes,'quote_once',side_effect=read),patch.object(a.x,'paged',side_effect=lambda names,*args:{s:[] for s in names}):
                report=a.capture(f,T+411*M,Path(tmp))
        self.assertEqual(report['status'],'closed')
        self.assertEqual(report['orders_submitted'],0)
        probe=report['feeds']['sip']['quality']['sip_volume_path_probe']
        self.assertEqual(probe['status'],'ok')
        self.assertEqual(probe['data']['symbols'],26)
        self.assertEqual(probe['data']['fingerprints']['historical_volume']['positive'],0)
        self.assertEqual(probe['data']['groups']['all']['slots'],26*78)
        self.assertNotIn('sip_volume_path_probe',report['feeds']['iex']['quality'])

        self.assertEqual(report['strategy_quote_plan']['planned_quote_keys'],1)
        self.assertEqual(report['strategy_quote_matched']['observed_both'],1)
        budget=report['strategy_quote_budget_shadow']['data']
        self.assertEqual(budget['planned'],1)
        self.assertEqual(budget['observed_neither'],1) # before strategy quote calls
        self.assertEqual(budget['requested_target_iex']['keys'],1)
        self.assertTrue(budget['potential_both_complete'])
        self.assertNotIn(SYM[0],str(budget))
        for feed in ('iex','sip'):
            self.assertEqual(report['feeds'][feed]['quality']['strategy_quote_capture']['data']['observed'],1)
        result=report['feeds']['iex']['quality']['confidence_core_matrix']['data']
        self.assertEqual(result['status'],'closed')
        self.assertEqual(len(result['variants']),24)
        self.assertNotIn('paired_ledgers',result)
        self.assertEqual(result['symbol_totals']['baseline']['reference'][SYM[0]]['count'],1)
        self.assertEqual(result['variants']['reference']['reference']['completed'],1)
        self.assertEqual(report['feeds']['sip']['quality']['confidence_core_matrix']['status'],'unavailable')
        sip=report['feeds']['sip']['quality']
        self.assertEqual(sip['prior_sip_cohort_receipt']['status'],'ok')
        self.assertEqual(sip['sip_prior_commitments']['universe']['status'],'ok')
        self.assertEqual(sip['sip_prior_commitments']['quality_cohort']['data']['symbols'],26)
        self.assertNotIn('rows',sip['sip_prior_commitments']['universe']['data'])
        self.assertEqual(sip['sip_prior_verification']['status'],'unavailable')

    def test_closed_rolling_cohort_reuses_universe_recovery(self):
        import copy
        from test_bot2_confidence_experiment import sample
        from test_bot2_expansion import DAY
        f,m,n,quotes,feed,through=sample()
        old=copy.deepcopy(f);prior_open=T-1440*M
        old['window']=a.x.session_window(dict(DAY,date=prior_open.date().isoformat()),prior_open)
        old['frozen_at']=(prior_open-M).isoformat()
        old['prior']=[(T-15*1440*M).isoformat()]+f['prior'][:-1]
        removed='AAA'
        old['volumes'][removed]=old['volumes'].pop(SYM[-1])
        old_names=sorted(old['volumes']);old_cohort=a.cohort.rank(old)
        self.assertIn(removed,old_cohort)
        h={s:[[10000]*78 for _ in range(14)] for s in old_names}
        native={s:{prior_open+i*5*M:bar(v=10000) for i in range(78)} for s in old_names}
        capture_time=prior_open+411*M
        commitments={label:{'status':'ok','data':a.sip_commitment.create(old,h,native,prior_open+389*M,capture_time,roster)}
            for label,roster in [('universe',old_names),('quality_cohort',old_cohort)]}
        old_report=dict(mode='PAPER_DRY_RUN',orders_submitted=0,status='closed',raw_retention='temporary_runner_only',
            session=old['window']['date'],through=(prior_open+389*M).isoformat(),captured_at=capture_time.isoformat(),
            snapshot_id=a.confidence.snapshot_id(old),quality_cohort={'symbols':old_cohort},
            feeds={'sip':{'status':'ok','quality':{'sip_prior_commitments':commitments}}})
        def history(names,opens,feed):
            self.assertEqual(feed,'sip')
            self.assertEqual(opens,[a.x.parse(v) for v in f['prior']])
            return {s:[[10000]*78 for _ in range(14)] for s in names}
        def read(get,symbol,stamp,feed):return tuple(quotes[symbol+'/'+stamp.isoformat()])
        with TemporaryDirectory() as tmp, patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a.x,'minutes',return_value=m),patch.object(a.bridge,'five',return_value=n),patch.object(a,'quote_quality',return_value={}),patch.object(a,'trade_gap_status',return_value='no_reported_trade'),patch.object(a.x,'history',side_effect=history) as calls,patch.object(a.strategy_quotes,'quote_once',side_effect=read),patch.object(a.x,'paged',side_effect=lambda names,*args:{s:[] for s in names}):
                r=a.capture(f,T+411*M,Path(tmp),old_report,capture_time+M,old)
        self.assertEqual(calls.call_count,2)
        self.assertEqual(calls.call_args_list[1].args[0],[removed])
        v=r['feeds']['sip']['quality']['sip_prior_verification']
        self.assertEqual(v['universe']['data']['status'],'matched')
        self.assertEqual(v['universe']['data']['matched_overlap_symbols'],499)
        self.assertEqual(v['quality_cohort']['data']['status'],'matched')
        self.assertEqual(v['quality_cohort']['data']['matched_overlap_symbols'],25)
        self.assertEqual(v['quality_cohort']['data']['new_unverified_symbols'],1)
        self.assertNotIn(removed,str(v))
        with TemporaryDirectory() as tmp, patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'0'}):
            with patch.object(a.x,'minutes',return_value=m),patch.object(a.bridge,'five',return_value=n),patch.object(a,'quote_quality',return_value={}),patch.object(a,'trade_gap_status',return_value='no_reported_trade'),patch.object(a.x,'history',side_effect=history) as calls,patch.object(a.strategy_quotes,'quote_once',side_effect=read),patch.object(a.x,'paged',side_effect=lambda names,*args:{s:[] for s in names}):
                r=a.capture(f,T+411*M,Path(tmp),old_report,capture_time+M)
        self.assertEqual(calls.call_count,1)
        for label,v in r['feeds']['sip']['quality']['sip_prior_verification'].items():
            self.assertEqual(v['data']['status'],'unavailable')
            self.assertEqual(v['data']['reason'],'prior frozen roster not recovered')

    def test_storage_size_aggregate(self):
        with TemporaryDirectory() as tmp:
            a.private_write(Path(tmp)/'iex.json',{'test':'a'*1000})
            sizes=a.temporary_size(Path(tmp))
            self.assertEqual(sizes['files'],1)
            self.assertGreater(sizes['raw_bytes'],sizes['gzip_bytes_estimate'])

    def test_read_only_required_before_network(self):
        with TemporaryDirectory() as tmp,patch.dict(os.environ,{'INTRADAY_PAPER_ORDERS':'1'}):
            with self.assertRaisesRegex(ValueError,'read-only'):
                a.capture(frozen(),T+60*M,Path(tmp))


if __name__=='__main__':
    unittest.main()

