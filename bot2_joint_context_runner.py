"""Isolated receipt collection coordinator for the proposed joint data pilot.

No executable entrypoint, credentials, deployment or automatic dispatch.
Caller must verify the exact frozen pre-open artifact, explicit one-run
authorization, date/owner and branch before constructing data-only transports.
Raw payloads live only within this call; output is counts and timestamps.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from threading import Event,Lock
from collections import Counter
import time
from bot2_joint_context_pilot import _scope,_iex_batches,_batches,review,plan,LAGS,M,S,_iex
from bot2_moomoo_readonly import _ms,code
from bot2_moomoo_pilot_run import quota_receipt
from bot2_dia_trade_attribution import review as dia_attribution,_valid_bar,_compare
from bot2_data_confidence import timestamp

ZERO={'status':'verified','total':300,'used':0,'remaining':300}
MAX_WALL=2400
def utcnow():return datetime.now(timezone.utc)

def wave(items,fn):
    if not 1<=len(items)<=3:raise ValueError('wave bound')
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        return [future.result() for future in (list(pool.submit(fn,x) for x in items))]

def _dia_rows(payload,receipt,p):
    data=payload.get('data') if isinstance(payload,dict) and payload.get('ret_code')==0 else None
    rows=data.get('kline_list') if isinstance(data,dict) else None
    if not isinstance(rows,list) or len(rows)>370:raise ValueError('invalid DIA rows')
    o,c=map(timestamp,(p['opening'],p['closing']));by={};status=Counter()
    for r in rows:
        if not isinstance(r,dict) or r.get('code')!=code('DIA'):raise ValueError('foreign DIA row')
        t=_ms(r.get('time_key'))
        if t is None or t.second or t.microsecond:raise ValueError('invalid DIA label')
        if not o<=t<=c:status['outside']+=1;continue
        if t>receipt:status['future']+=1;continue
        if t in by:by[t]=None;status['duplicate']+=1;continue
        v=tuple(r.get(k) for k in ('open_price','high_price','low_price','close_price','volume'))
        by[t]=v if r.get('date')==int(p['session'].replace('-','')) and _valid_bar(v) else None
        if by[t] is None:status['invalid']+=1
    return by,dict(status)

def _dia_summary(p,d,first,later,sip,trade,ix,audit):
    a,ar,x=first;b,br,y=later
    rows,ca=_dia_rows(x,ar,p);second,cb=_dia_rows(y,br,p);ref={}
    for k,t in enumerate((d-16*M,d-M)):
        r=sip[k].get(5);v=r['payload']['bars'].get('DIA',[]) if r else []
        ref[t]=tuple(v[0].get(q) for q in ('o','h','l','c','v')) if len(v)==1 else None
        if ref[t] is not None and not _valid_bar(ref[t]):ref[t]=None
    attribution=dia_attribution(d,audit,trade,ref,(a,ar,rows))
    out={}
    for name,offset in (('open_label',0),('close_label',1)):
        label=d-M+offset*M;u,v=rows.get(label),second.get(label)
        stable=_compare(u,v)=='ohlcv_agree'
        out[name]=dict(target_first_available=u is not None,target_receipt_lag=(ar-d).total_seconds(),
            later_stable=stable,reference_result=_compare(u,ref[d-M]),
            at_cutoff={str(lag):dict(
                received_target=bool(u is not None and d<=a<=ar<=d+lag*S),
                independently_fresh_iex_quote=(lambda x: x is not None and x[0]<=5)(
                    _iex(ix[1],p,d,d+lag*S)[0].get('DIA')))
                for lag in LAGS})
    return dict(modes=out,first_row_counts=ca,later_row_counts=cb,attribution=attribution,
                final_bar_semantics_verified=False,actual_provider_method_verified=False)

def collect(snapshot,published,prior_dates,decision,mmclient,aclient,*,clock=utcnow,sleep=time.sleep,
            run_wave=wave,timing_plan=None):
    """One fixed window only. Actual transport caller separately approved.

    Two concurrent provider streams at each anchor. IEX 3/2/1 wave order;
    every response is assessed at the same cutoff; no retry when late.
    """
    p,d=_scope(snapshot,published,prior_dates,decision);spec=plan(snapshot,published,prior_dates,d)
    start=timestamp(clock());deadline=start+MAX_WALL*S;stop=Event();lock=Lock()
    log=[];seen=set();moomoo=[{},{}];iex=[{},{}];sip=[{},{}];trades={}
    out=dict(version=spec['version'],session=p['session'],snapshot_id=p['snapshot_id'],
      decision=d.isoformat(),started_at=start.isoformat(),status='not_started',orders_submitted=0,
      subscriptions_created=0,admitted_for_execution=False,historical_raw_retained=False,
      moomoo_request_max=8,alpaca_request_max=28,requests=log)
    def now():
        t=timestamp(clock())
        if t<start or t>=deadline:raise ValueError('clock_or_wall_budget')
        return t
    def wait(t):
        before=now()
        if t-before>25*M:raise ValueError('wait outside fixed window')
        while before<t:
            if stop.is_set():raise ValueError('stopped')
            sleep(min(2,(t-before).total_seconds()))
            after=now()
            if after<=before:raise ValueError('nonadvancing clock')
            before=after
    def call(provider,name):
        if stop.is_set():raise ValueError('stopped')
        t=now()
        with lock:
            key=(provider,name)
            n=sum(v[0]==provider for v in seen)
            if key in seen or n>=({'moomoo':8,'alpaca':28}[provider]):raise ValueError('request bound')
            seen.add(key);r=dict(provider=provider,name=name,requested_at=t.isoformat(),status='started');log.append(r)
        try:
            data=(mmclient if provider=='moomoo' else aclient).read(name)
            a=now()
            if a<t or not isinstance(data,dict):raise ValueError('invalid receipt')
            r.update(received_at=a.isoformat(),status='received')
            return t,a,data
        except Exception:
            r['status']='failed';stop.set();raise
    def record(k,kind,i,t,a,payload):
        names=(_batches(p) if kind=='moomoo' else _iex_batches(p))[i]
        r=dict(names=names,requested_at=t.isoformat(),received_at=a.isoformat(),payload=payload)
        if kind=='iex':r['feed']='iex'
        (moomoo if kind=='moomoo' else iex)[k][i]=r
    def anchor(k,base):
        if timing_plan is not None:
            # Opt-in challenger only. Old immutable pilot and original
            # decision cutoff remain unchanged. Each transport starts on
            # its own prospectively locked lead, not a common 4s offset.
            from bot2_joint_timing_repair import capture_provider
            def one_provider(kind):
                vendor='moomoo' if kind=='moomoo' else 'alpaca'
                prefix='mm' if kind=='moomoo' else 'iex'
                r=capture_provider(timing_plan,kind,base,clock=now,wait_until=wait,
                    read=lambda i:call(vendor,f'{prefix}_{k}_{i}')[2],run_wave=run_wave)
                for i,x in r['receipts'].items():
                    record(k,kind,i,x['requested_at'],x['received_at'],x['payload'])
                return dict(provider=kind,attempted=r['attempted'],
                            missing_batches=r['missing_batches'],stop=r['stopped'])
            # Slow provider starts first; IEX runs independently nearer cutoff.
            out['timing_repair']['anchors'].append(run_wave(('moomoo','iex'),one_provider))
            return
        wait(base-4*S)
        def mm(_):
            for i in range(2):
                if now()>=base+5*S:break
                t,a,pay=call('moomoo',f'mm_{k}_{i}')
                if a>base+5*S:break
                record(k,'moomoo',i,t,a,pay)
        def al(_):
            def one(i):
                if now()>=base+5*S:return
                t,a,pay=call('alpaca',f'iex_{k}_{i}')
                if a<=base+5*S:record(k,'iex',i,t,a,pay)
            for indices in ((0,1,2),(3,4),(5,)):
                if now()>=base+5*S:break
                if indices==(5,) and len(iex[k])!=5:break
                run_wave(indices,one)
        # Independent transports may overlap; never exceed three IEX sockets.
        run_wave((mm,al),lambda f:f(None))
    try:
        first_anchor=d-15*M
        if not first_anchor-2*M<=start<=first_anchor-25*S:
            out['status']='outside_predeclared_start_window';return out
        if timing_plan is not None:
            from bot2_joint_timing_repair import provider_window
            for provider in ('iex','moomoo'):
                for base in (first_anchor,d):
                    provider_window(timing_plan,provider,base)
            out['timing_repair']=dict(version=timing_plan['version'],
                 plan_digest=timing_plan['plan_digest'],
                 leads_seconds=timing_plan['leads_seconds'],anchors=[])
        _,_,raw=call('moomoo','quota_before');out['quota_before']=quota_receipt(raw)
        if out['quota_before']!=ZERO:out['status']='quota_not_clear';return out
        anchor(0,first_anchor);anchor(1,d)
        wait(d);dia1=call('moomoo','dia_first')
        if dia1[1]>=d+M:raise ValueError('DIA first target too late')
        wait(dia1[1]+M);dia2=call('moomoo','dia_later')
        _,_,raw=call('moomoo','quota_after');out['quota_after']=quota_receipt(raw)
        if out['quota_after']!=ZERO:out['status']='quota_unverified';return out
        wait(d+20*M)
        for k,cut in enumerate((first_anchor,d)):
            for i,names in enumerate(_iex_batches(p)):
                t,a,raw=call('alpaca',f'sip_{k}_{i}')
                sip[k][i]=dict(names=names,requested_at=t.isoformat(),received_at=a.isoformat(),payload=raw,
                                  label=(cut-M).isoformat(),feed='sip')
        for k,t in enumerate((d-16*M,d-M)):
            pages=[];token=None;req=None;rec=None
            for j in range(2):
                a,b,raw=call('alpaca',f'dia_trade_{k}_{j}')
                if req is None:req=a
                rec=b;pages.append(dict(request_page_token=token,payload=raw))
                token=raw.get('next_page_token')
                if token is None:break
            trades[t]=dict(symbol='DIA',feed='sip',start=t.isoformat(),end=(t+M).isoformat(),
                           requested_at=req.isoformat(),received_at=rec.isoformat(),pages=pages)
        a=now();out['context']=review(snapshot,published,prior_dates,d,a,moomoo,iex,sip)
        out['dia']=_dia_summary(p,d,dia1,dia2,sip,trades,iex,a)
        out['status']='completed_diagnostic_only'
    except Exception:
        stop.set();out['status']='stopped_or_unavailable'
        out['reason']='provider_or_clock_or_receipt_failure'
    finally:
        out['finished_at']=timestamp(clock()).isoformat()
        out['request_counts']={k:sum(v['provider']==k for v in log) for k in ('moomoo','alpaca')}
        out['observed_batch_counts']={k:[len(x) for x in rows] for k,rows in (
            ('moomoo',moomoo),('iex',iex),('mature_sip',sip))}
    return out
