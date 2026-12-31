"""One-time Dec31 read-only Bot 2 diagnostic, no automatic entrypoint/job.
Authenticated caller must verify immutable source, owner, pre-open artifact
and unique approved dispatch. Results are aggregate; raw payloads in memory.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib, http.client, json, re, ssl, threading, time, zipfile
from urllib.parse import urlencode
from bot2_crossfeed_asof import _dt, M
from bot2_data_confidence import valid, prior_quote
from bot2_ranked_data_challenger import freeze,digest
from bot2_native_context_receipts import proposal,normalize
from bot2_native_context_rolling50 import review,select_targets
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import classify,counts,totals,THRESHOLDS

S=timedelta(seconds=1)
DAY='2026-12-31'
PUB='2026-12-31T11:05:27+00:00'
PRIOR=['2026-12-'+x for x in ['09','10','11','14','15','16','17','18','21','22','23','28','29','30']]
DECISIONS=tuple(datetime.fromisoformat(DAY+'T'+x+'-06:00') for x in ('14:00:00','14:05:00'))
START=datetime.fromisoformat(DAY+'T13:45:00-06:00')
END=datetime.fromisoformat(DAY+'T14:30:00-06:00')
ARCHIVE_SHA='76e8f8ac16c20576087b40862c58ac15f4acb0adb34e2bd0b814439e4e23e155'
SNAPSHOT='90ccfb5c54a962a80f6205048bb1813dd1c8a51459cd88f8929bfc1ddf9b8a5f'
MAX_GETS=36
MAX_BYTES=4*1024*1024
VERSION='native_context_dec31_one_time_v1'

def clock():return datetime.now(timezone.utc)

def frozen(path):
    raw=path.read_bytes()
    if len(raw)!=1155838 or hashlib.sha256(raw).hexdigest()!=ARCHIVE_SHA:
        raise ValueError('archive mismatch')
    with zipfile.ZipFile(path) as z:
        if z.namelist()!=['session.json'] or z.getinfo('session.json').file_size>8*1024*1024:
            raise ValueError('archive member')
        snapshot=json.loads(z.read('session.json'))
    p=freeze(snapshot,PUB,PRIOR)
    if p['session']!=DAY or p['snapshot_id']!=SNAPSHOT or len(p['original_cohort'])!=26:
        raise ValueError('frozen provenance')
    for d in DECISIONS:proposal(snapshot,PUB,PRIOR,d)
    return snapshot

def bar_params(names,feed,start,end,frame='1Min'):
    return dict(symbols=','.join(names),feed=feed,timeframe=frame,
                start=start.isoformat(),end=end.isoformat(),limit=10000,adjustment='raw')

class Transport:
    """Only finite data GETs explicitly registered by the scoped runner.
    Dynamic symbols restricted to authenticated frozen stock roster and four
    benchmarks; exact plan slots, concurrency, no redirects/retries.
    """
    def __init__(self,snapshot,key,secret,*,verified=False):
        if verified is not True or not all(isinstance(v,str) and re.fullmatch(r'[!-~]{1,256}',v) for v in (key,secret)):
            raise ValueError('data credential not verified')
        p=freeze(snapshot,PUB,PRIOR)
        self.names=set(p['ranked'])|set(BENCHMARKS);self.key=key;self.secret=secret
        self.o,self.c=map(_dt,(p['opening'],p['closing']))
        self.used=set();self.active=0;self.blocked=False;self.lock=threading.Lock()
    def read(self,slot,endpoint,params):
        # No external URLs, methods, pagination tokens, arbitrary query keys.
        names=params.get('symbols','').split(',')
        if not names or len(names)>168 or len(names)!=len(set(names)) or not set(names)<=self.names:
            raise ValueError('request roster')
        if endpoint=='/v2/stocks/quotes/latest':
            if set(params)!={'symbols','feed'} or params['feed']!='iex':
                raise ValueError('quote scope')
        elif endpoint=='/v2/stocks/bars':
            if (set(params)!={'symbols','feed','timeframe','start','end','limit','adjustment'}
                or params['feed'] not in ('iex','sip') or params['timeframe'] not in ('1Min','5Min')
                or params['limit']!=10000 or params['adjustment']!='raw'
                or not self.o<=_dt(params['start'])<=_dt(params['end'])<self.c):
                raise ValueError('bar scope')
            if params['feed']=='sip' and (_dt(params['end'])-_dt(params['start'])>=M or params['timeframe']!='1Min'):
                raise ValueError('reference scope')
        else:raise ValueError('endpoint not allowed')
        with self.lock:
            if self.blocked or slot in self.used or len(self.used)>=MAX_GETS or self.active>=3 or clock()>=END:
                raise ValueError('request bound')
            self.used.add(slot);self.active+=1
        conn=None
        try:
            conn=http.client.HTTPSConnection('data.alpaca.markets',timeout=3 if endpoint.endswith('latest') else 12,
                                            context=ssl.create_default_context())
            conn.request('GET',endpoint+'?'+urlencode(params),headers={
                'APCA-API-KEY-ID':self.key,'APCA-API-SECRET-KEY':self.secret,'Accept':'application/json'})
            rsp=conn.getresponse()
            if rsp.status!=200:raise ValueError('http_non_200')
            raw=rsp.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise ValueError('oversize_response')
            p=json.loads(raw)
            if not isinstance(p,dict):raise ValueError('response_shape')
            return p
        except Exception:
            with self.lock:self.blocked=True
            raise ValueError('transport_stopped') from None
        finally:
            with self.lock:self.active-=1
            if conn is not None:conn.close()

def quote_rows(payload,names,requested,received,cut,opening):
    rows=payload.get('quotes')
    if not isinstance(rows,dict) or set(rows)-set(names):raise ValueError('foreign quote response')
    out=[]
    if not requested<=received<cut:return out
    for s,q in rows.items():
        try:
            t=_dt(q['t'])
            if not opening<=t<=received:continue
            out.append(dict(source='iex',symbol=s,t=t,received_at=received,
                            **{k:q.get(k) for k in ('bp','ap','bs','as')}))
        except (ValueError,TypeError,KeyError):continue
    return out

def minute_rows(payload,names,start,end,requested,received,source):
    rows=payload.get('bars')
    if ('next_page_token' not in payload or payload['next_page_token'] not in (None,'')
            or not isinstance(rows,dict) or set(rows)-set(names)):
        raise ValueError('incomplete minute response')
    out=[]
    for s,body in rows.items():
        if not isinstance(body,list) or len(body)>390:raise ValueError('invalid minute rows')
        seen=set()
        for r in body:
            t=_dt(r['t'])
            if not start<=t<=end or (t-start)%M or t in seen:raise ValueError('minute label')
            seen.add(t)
            out.append(dict(source=source,symbol=s,label=t,revision_at=requested,received_at=received,
                            **{k:r.get(k) for k in ('o','h','l','c','v')},volume_unit='shares_per_minute'))
    return out

def pair_context(roster,left,right,a,b):
    def bands(rows,cut):
        return {q['symbol']:(q['bp'],q['ap']) for q in rows
                if prior_quote(q,cut)=='fresh' and q['ap']/q['bp']<=1.002}
    x,y=bands(left,a),bands(right,b); signs={}
    for s in roster:
        if s not in x or s not in y:signs[s]=None;continue
        lo,hi=x[s];newlo,newhi=y[s]
        # Separated executable envelopes only, not invented direction from overlap.
        signs[s]=1 if newlo>hi else -1 if newhi<lo else None
    t=totals(roster,signs)
    return dict(fresh_first=sum(s in x for s in roster),fresh_last=sum(s in y for s in roster),
                fresh_both=sum(s in x and s in y for s in roster),known_direction=t[1],
                all_targets_peer_coverage=t[1]>=376,
                threshold_counts={str(k):dict(Counter(classify(*counts(roster,signs,s,t),k)
                    if counts(roster,signs,s,t)[1]>=375 else 'unknown' for s in roster)) for k in THRESHOLDS})

def collect(snapshot,reader,*,now=clock,sleep=time.sleep,wave=None):
    """Fixed two decisions; transport and clock injected for offline tests.
    All target selection happens before the actual decision. No late retry.
    """
    p=freeze(snapshot,PUB,PRIOR);o=_dt(p['opening']);roster=p['ranked']
    batches=tuple(tuple(roster+BENCHMARKS)[i:i+168] for i in (0,168,336))
    used=set();log=[];lock=threading.Lock();entries={};control={}
    report=dict(version=VERSION,session=DAY,snapshot_id=p['snapshot_id'],
                decision_times=[d.isoformat() for d in DECISIONS],request_cap=MAX_GETS,
                status='not_started',orders_submitted=0,admitted_for_execution=False,raw_retention=False)
    def wait(t):
        if t>=END:raise ValueError('outside window')
        while now()<t:
            sleep(min(2,(t-now()).total_seconds()))
        if now()>=END:raise ValueError('end reached')
    def call(slot,endpoint,params):
        with lock:
            if slot in used or len(used)>=MAX_GETS:raise ValueError('request cap')
            used.add(slot);r=dict(slot=slot,requested_at=now().isoformat(),status='started');log.append(r)
        req=_dt(r['requested_at'])
        try:
            payload=reader(slot,endpoint,params);rec=now()
            r.update(received_at=rec.isoformat(),status='received')
            return req,rec,payload
        except Exception:
            r['status']='failed';raise
    def parallel(items,f):
        if wave is not None:return wave(items,f)
        with ThreadPoolExecutor(max_workers=3) as pool:return list(pool.map(f,items))
    def fullquotes(t,k):
        wait(t-3.5*S)
        def one(i):
            req,rec,data=call(f'quote_{k}_{i}','/v2/stocks/quotes/latest',
                              dict(symbols=','.join(batches[i]),feed='iex'))
            return quote_rows(data,batches[i],req,rec,t,o)
        return [q for rows in parallel(range(3),one) for q in rows]
    def native(d,k):
        wait(d-4*M)
        spec=proposal(snapshot,PUB,PRIOR,d)
        def one(i):
            b=spec['batches'][i];req,rec,data=call(f'native_{k}_{i}',b['endpoint'],b['params'])
            return normalize(snapshot,PUB,PRIOR,d,i,dict(endpoint=b['endpoint'],params=b['params'],
                requested_at=req,received_at=rec,payload=data))
        return [r for rows in parallel(range(3),one) for r in rows]
    def mins(d,k,selected):
        wait(d-M+2*S)
        end=d-M-S;bs=[selected[i:i+25] for i in range(0,len(selected),25)]
        def one(i):
            b=bs[i];req,rec,pay=call(f'targetminute_{k}_{i}','/v2/stocks/bars',bar_params(b,'iex',o,end))
            if rec>=d:return []
            return minute_rows(pay,b,o,d-2*M,req,rec,'iex')
        return [r for rows in parallel(range(len(bs)),one) for r in rows] if bs else []
    def targetquote(d,k,selected):
        if not selected:return []
        wait(d-1.25*S)
        if now()>=d:return []
        req,rec,pay=call(f'targetquote_{k}','/v2/stocks/quotes/latest',dict(symbols=','.join(selected),feed='iex'))
        return quote_rows(pay,selected,req,rec,d,o)
    def reference(d,k):
        wait(d+20*M)
        out=[]
        for j,t in enumerate((d-21*M,d-6*M)):
            def one(i):
                b=batches[i];req,rec,pay=call(f'sip_{k}_{j}_{i}','/v2/stocks/bars',
                    bar_params(b,'sip',t,t+M-S))
                return minute_rows(pay,b,t,t,req,rec,'sip')
            out.extend(r for rows in parallel(range(3),one) for r in rows)
        return out
    try:
        if not START-3*M<=now()<START-5*S:
            report['status']='missed_launch_window';return report
        for k,d in enumerate(DECISIONS):
            t=d-15*M
            control[t]=fullquotes(t,'early'+str(k))
        for k,d in enumerate(DECISIONS):
            n=native(d,k)
            sel=select_targets(snapshot,PUB,PRIOR,d,now(),n)
            m=mins(d,k,sel)
            q=fullquotes(d,'late'+str(k))
            tq=targetquote(d,k,sel)
            wait(d)
            # Target audit uses dedicated quote only; independently compared to
            # full-universe quote-pair control, never source-merge.
            r=review(snapshot,PUB,PRIOR,d,now(),n,minute_receipts=m,quotes=tq)
            if r['selected_sha256']!=digest(sel):raise ValueError('selection mismatch')
            entries[k]=dict(native=n,minute=m,quotes=tq,selection=sel,
                aggregate=r,control=pair_context(roster,control[d-15*M],q,d-15*M,d))
        for k,d in enumerate(DECISIONS):
            r=entries[k];ref=reference(d,k)
            r['aggregate']=review(snapshot,PUB,PRIOR,d,now(),r['native'],minute_receipts=r['minute'],
                                 quotes=r['quotes'],mature_reference=ref)
            if r['aggregate']['selected_sha256']!=digest(r['selection']):raise ValueError('reference leaked into selection')
        report['status']='completed_diagnostic_only'
    except Exception:
        report['status']='stopped_or_unavailable'
        report['reason']='clock_transport_or_validation_failure'
    finally:
        report['entries']=[dict(decision=DECISIONS[k].isoformat(),native=v['aggregate'],
              quote_control=v['control']) for k,v in sorted(entries.items())]
        if len(entries)==2:
            a,b=entries[0]['selection'],entries[1]['selection']
            report['rotation']=dict(overlap=len(set(a)&set(b)),added=len(set(b)-set(a)),removed=len(set(a)-set(b)))
        report['requests']=log;report['request_count']=len(used)
        report['finished_at']=now().isoformat()
    return report
