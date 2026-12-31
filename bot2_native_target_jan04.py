"""One-time Jan 4 authorized data-only pilot; aggregate output only.

Provider access exclusively GET data.alpaca.markets, 28 planned slots max.
GitHub wrapper must verify date, trusted frozen archive, immutable source and
one-run gate before passing credentials. No orders, subscriptions or retries.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import hashlib,http.client,json,re,ssl,threading,time,zipfile
from urllib.parse import urlencode
from bot2_crossfeed_asof import _dt,_index,_at,M
from bot2_native_context_receipts import proposal as context_proposal,normalize
from bot2_native_context_rolling50 import review as context_review,_context,_shape,MIN_PEERS,_native_index,_native_at
from bot2_native_target_request_plan import proposal,normalize_native_history,MAX_TWO_DECISIONS
from bot2_native_target_support import review as support_review,_index_history,_bar
from bot2_native_technical_challenger import review as technical_review
from bot2_ranked_data_challenger import freeze,digest
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import totals,counts
from bot2_coherent_input_shadow import _quote_index,_quote

DAY='2027-01-04'
PRIOR=['2026-12-'+x for x in ('10','11','14','15','16','17','18','21','22','23','28','29','30','31')]
DECISIONS=tuple(datetime.fromisoformat(DAY+'T'+x+'-06:00') for x in ('09:20:00','09:25:00'))
S=timedelta(seconds=1)
START=DECISIONS[0]-4*M
END=DECISIONS[-1]+22*M
MAX_GETS=MAX_TWO_DECISIONS
MAX_BYTES=4*1024*1024
VERSION='native_target_jan04_one_time_v1'
NAME='bot2-frozen-2027-01-04-be1c39be6b8fdf8495960f451c74cd8d1a407e98'


def clock():return datetime.now(timezone.utc)


def frozen(path,meta):
    """Wrapper authenticates metadata/producer; independently verify exact bytes."""
    if (meta.get('name')!=NAME or meta.get('expired') is not False or
        type(meta.get('id')) is not int or meta['id']<=0 or
        not re.fullmatch('sha256:[0-9a-f]{64}',meta.get('digest','')) or
        type(meta.get('size_in_bytes')) is not int or not 0<meta['size_in_bytes']<=8*1024*1024):
        raise ValueError('invalid frozen metadata')
    raw=path.read_bytes()
    if len(raw)!=meta['size_in_bytes'] or 'sha256:'+hashlib.sha256(raw).hexdigest()!=meta['digest']:
        raise ValueError('archive mismatch')
    with zipfile.ZipFile(path) as z:
        if z.namelist()!=['session.json'] or z.getinfo('session.json').file_size>8*1024*1024:
            raise ValueError('archive member')
        snap=json.loads(z.read('session.json'))
    pub=meta['created_at']
    p=freeze(snap,pub,PRIOR)
    if p['session']!=DAY or len(p['original_cohort'])!=26:
        raise ValueError('frozen provenance')
    for d in DECISIONS:context_proposal(snap,pub,PRIOR,d)
    return snap,pub


class Transport:
    """No generic action API: exact planner slots, timing, roster and endpoint."""
    def __init__(self,snapshot,pub,key,secret,*,verified=False):
        if verified is not True or not all(isinstance(v,str) and re.fullmatch(r'[!-~]{1,256}',v) for v in (key,secret)):
            raise ValueError('data credentials not verified')
        p=freeze(snapshot,pub,PRIOR)
        self.names=set(p['ranked'])|set(BENCHMARKS)
        self.o,self.c=map(_dt,(p['opening'],p['closing']))
        self.key=key;self.secret=secret;self.used=set();self.active=0;self.blocked=False
        self.lock=threading.Lock();self.planned={}
    def register(self,slot,spec,earliest,latest):
        """Called only by fixed collect() with authenticated planner output."""
        if slot in self.planned or len(self.planned)>=MAX_GETS or not earliest<latest<=END:
            raise ValueError('invalid slot registration')
        self.planned[slot]=(spec['endpoint'],dict(spec['params']),earliest,latest)
    def read(self,slot,endpoint,params):
        planned=self.planned.get(slot)
        if planned is None or (endpoint,params)!=planned[:2] or not planned[2]<=clock()<planned[3]:
            raise ValueError('unplanned or mistimed slot')
        names=params.get('symbols','').split(',')
        if not names or len(names)>168 or len(names)!=len(set(names)) or not set(names)<=self.names:
            raise ValueError('request roster')
        if endpoint=='/v2/stocks/quotes/latest':
            if set(params)!={'symbols','feed'} or params['feed']!='iex' or len(names)>50:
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
            if self.blocked or slot in self.used or len(self.used)>=MAX_GETS or self.active>=3:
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
            result=json.loads(raw)
            if not isinstance(result,dict):raise ValueError('response_shape')
            return result
        except Exception:
            with self.lock:self.blocked=True
            raise ValueError('transport_stopped') from None
        finally:
            with self.lock:self.active-=1
            if conn is not None:conn.close()


def minute_rows(spec,payload,req,rec,cut):
    p=spec['params'];names=spec['names']
    start,end=map(_dt,(p['start'],p['end']))
    if ('next_page_token' not in payload or payload['next_page_token'] not in (None,'')
        or not isinstance(payload.get('bars'),dict) or set(payload['bars'])-set(names)):
        raise ValueError('incomplete minute response')
    if not req<=rec<cut:raise ValueError('late minute receipt')
    out=[]
    for s,rows in payload['bars'].items():
        if not isinstance(rows,list) or len(rows)>390:raise ValueError('invalid minute rows')
        seen=set()
        for r in rows:
            t=_dt(r['t'])
            if not start<=t<=end or (t-start)%M or t in seen:raise ValueError('minute label')
            seen.add(t)
            out.append(dict(source=p['feed'],symbol=s,label=t,revision_at=req,received_at=rec,
                            **{k:r.get(k) for k in ('o','h','l','c','v')},volume_unit='shares_per_minute'))
    return out


def quote_rows(spec,payload,req,rec,d,o):
    rows=payload.get('quotes')
    if not isinstance(rows,dict) or set(rows)-set(spec['names']):raise ValueError('foreign quote response')
    if not req<=rec<d:return []
    out=[]
    for s,q in rows.items():
        try:
            t=_dt(q['t'])
            if not o<=t<=rec:continue
            out.append(dict(source='iex',symbol=s,t=t,received_at=rec,
                            **{k:q.get(k) for k in ('bp','ap','bs','as')}))
        except (ValueError,TypeError,KeyError):continue
    return out


def matched_minute(snapshot,pub,d,s,a,context,native,minute,quotes):
    p=freeze(snapshot,pub,PRIOR);o,c=map(_dt,(p['opening'],p['closing']))
    signs,_,_,_,names,_,_=_context(p,o,c,d,s,s,context)
    ix=_index(minute,set(names),o,c,a)[0];qi=_quote_index(quotes,set(names),o,a)
    hi=_index_history(native,set(names),o,c,a)
    ci=_native_index(context,set(p['ranked'])|set(BENCHMARKS),o,c,s)
    n=int((d-5*M-o)//(5*M))
    total=totals(p['ranked'],signs);bench=all(signs[x] is not None for x in BENCHMARKS)
    shape=joint=native_joint=added=lost=0
    for name in names:
        ok=_shape([_at(ix,'iex',name,o+j*M,'open',d) for j in range(int((d-5*M-o)//M))])
        shape+=ok
        gate=bool(bench and signs[name] is not None and counts(p['ranked'],signs,name,total)[1]>=MIN_PEERS and _quote(qi,name,d)=='fresh')
        bars=[_bar(hi,name,o+j*5*M,d) for j in range(n)]
        new=bool(n>=5 and all(bars) and tuple(_native_at(ci,name,t,s)[1] for t in (d-25*M,d-10*M))==(bars[-4][0][3],bars[-1][0][3]))
        joint+=bool(ok and gate);native_joint+=bool(new and gate)
        added+=bool(new and not ok and gate);lost+=bool(ok and not new and gate)
    return dict(selected_count=len(names),same_age_minute_shape=shape,same_age_minute_joint=joint,native_joint=native_joint,added=added,lost=lost)


def collect(snapshot,pub,reader,*,authorize=None,now=clock,sleep=time.sleep,wave=None,prior_native_verified=False):
    p=freeze(snapshot,pub,PRIOR);o=_dt(p['opening']);used=set();log=[];lock=threading.Lock();entries={}
    result=dict(version=VERSION,session=DAY,snapshot_id=p['snapshot_id'],
                decision_times=[d.isoformat() for d in DECISIONS],request_cap=MAX_GETS,
                status='not_started',orders_submitted=0,admitted_for_execution=False,
                raw_retention=False,prior_native_provenance_verified=prior_native_verified is True)
    def wait(t):
        while now()<t:sleep(min(2,(t-now()).total_seconds()))
        if now()>=END:raise ValueError('end reached')
    def call(slot,spec,earliest,latest):
        req=now()
        if not earliest<=req<latest:raise ValueError('slot timing')
        with lock:
            if slot in used or len(used)>=MAX_GETS:raise ValueError('request bound')
            if authorize is not None:authorize(slot,spec,earliest,latest)
            used.add(slot);r=dict(slot=slot,requested_at=req.isoformat(),status='started');log.append(r)
        try:
            data=reader(slot,spec['endpoint'],spec['params']);rec=now()
            r.update(received_at=rec.isoformat(),status='received')
            return req,rec,data
        except Exception:
            r['status']='failed';raise
    def parallel(items,f):
        if wave is not None:return wave(items,f)
        with ThreadPoolExecutor(max_workers=3) as pool:return list(pool.map(f,items))
    try:
        # Never start a late diagnostic or move either registered decision.
        if not START-30*M<=now()<START-5*S:
            result['status']='missed_launch_window';return result
        for k,d in enumerate(DECISIONS):
            t=d-4*M;wait(t)
            spec=context_proposal(snapshot,pub,PRIOR,d)
            def ctx(i):
                b=spec['batches'][i];req,rec,data=call(f'{k}:context_{i}',b,t,d-M)
                return normalize(snapshot,pub,PRIOR,d,i,dict(endpoint=b['endpoint'],params=b['params'],
                                  requested_at=req,received_at=rec,payload=data))
            context=[r for rows in parallel(range(3),ctx) for r in rows]
            selection_at=now()
            plan=proposal(snapshot,pub,PRIOR,d,selection_at,context)
            if selection_at>=d-M:raise ValueError('late selection')
            detail=plan['detailed'];native=[];minute=[];spy=[];quotes=[]
            if detail:
                b=detail['native_history'];req,rec,data=call(f'{k}:native_history',b,selection_at,d-M)
                native=normalize_native_history(plan,dict(endpoint=b['endpoint'],params=b['params'],
                       requested_at=req,received_at=rec,payload=data))
                b=detail['spy_volatility'];req,rec,data=call(f'{k}:spy_volatility',b,selection_at,d-M)
                spy=minute_rows(b,data,req,rec,d)
                t=d-M+2*S;wait(t)
                def one(label):
                    b=detail[label];req,rec,data=call(f'{k}:{label}',b,t,d-2*S)
                    return minute_rows(b,data,req,rec,d)
                minute=[r for rows in parallel([x for x in detail if x.startswith('minute_control_')],one) for r in rows]
                t=d-1.25*S;wait(t)
                b=detail['target_quote'];req,rec,data=call(f'{k}:target_quote',b,t,d)
                quotes=quote_rows(b,data,req,rec,d,o)
            wait(d);a=now()
            support=support_review(snapshot,pub,PRIOR,d,selection_at,a,context,native,minute,quotes)
            tech=technical_review(snapshot,pub,PRIOR,d,selection_at,a,context,native,spy,quotes,
                                  prior_native_verified=prior_native_verified)
            if not support['selected_sha256']==tech['selection_sha256']==plan['selected_sha256']:
                raise ValueError('selection mismatch')
            z=matched_minute(snapshot,pub,d,selection_at,a,context,native,minute,quotes)
            if z['native_joint']!=support['native_joint']:raise ValueError('joint count mismatch')
            entries[k]=dict(context=context,plan=plan,minute=minute,quotes=quotes,support=support,
                            technical=tech,matched=z,reference=None)
        for k,d in enumerate(DECISIONS):
            entry=entries[k];t=d+20*M;wait(t)
            ref=[]
            labels=list(entry['plan']['reference'])
            for j in (0,3):
                def ref_call(label):
                    b=entry['plan']['reference'][label];req,rec,data=call(f'{k}:{label}',b,t,min(t+M,END))
                    return minute_rows(b,data,req,rec,END)
                ref.extend(r for rows in parallel(labels[j:j+3],ref_call) for r in rows)
            review=context_review(snapshot,pub,PRIOR,d,now(),entry['context'],
                     minute_receipts=entry['minute'],quotes=entry['quotes'],mature_reference=ref)
            if review['selected_sha256']!=entry['plan']['selected_sha256']:raise ValueError('selection changed')
            entry['reference']=review
        result['status']='completed_diagnostic_only'
    except Exception:
        result['status']='stopped_or_unavailable'
        result['reason']='clock_transport_or_validation_failure'
    finally:
        # Never persist names, quotes, OHLCV, request params or credentials.
        result['entries']=[dict(decision=DECISIONS[k].isoformat(),support=v['support'],
             technical=v['technical'],age_matched_minute=v['matched'],reference=v['reference']) for k,v in sorted(entries.items())]
        if len(entries)==2:
            x,y=[set(v['plan']['detailed'].get('target_quote',{}).get('names',())) for v in entries.values()]
            result['rotation']=dict(overlap=len(x&y),added=len(y-x),removed=len(x-y))
        result['requests']=log;result['request_count']=len(used);result['finished_at']=now().isoformat()
    return result
