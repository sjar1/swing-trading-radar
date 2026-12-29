"""One owner-authorized Dec30 DIA-only price-context experiment.
Read only. 7 fixed decision cutoffs. At each, one Tiingo plus one IEX GET,
then 20m30s later a Tiingo reread and one mature SIP GET. No retries,
redirects, raw output, trading endpoints, subscriptions or orders.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
from urllib.parse import urlencode
from zoneinfo import ZoneInfo
import http.client,json,os,ssl,time
from bot2_dia_price_context_shadow import review_decision,_pair,_valid,TOL
from bot2_tiingo_benchmark_pilot import unique,bad_constant
from bot2_data_confidence import timestamp

NY=ZoneInfo('America/New_York')
UTC=timezone.utc
DAY='2026-12-30'
M=timedelta(minutes=1)
S=timedelta(seconds=1)
OPEN=datetime.fromisoformat(DAY+'T09:30:00').replace(tzinfo=NY)
CLOSE=OPEN+390*M
FIRST=OPEN+105*M # 11:15 ET / 10:15 CT
DECISIONS=tuple(FIRST+i*5*M for i in range(7))
MATURE_DELAY=20*M+30*S
LAUNCH=FIRST-15*M
MAX_BYTES=2*1024*1024
HOSTS={'tiingo':'api.tiingo.com','iex':'data.alpaca.markets','sip':'data.alpaca.markets'}
GATE='BOT2_TIINGO_DIA_PILOT_AUTHORIZED'

class Stop(Exception):pass

def now():return datetime.now(UTC)

def event_plan():
    return tuple(sorted([(d,d,'live') for d in DECISIONS]+[(d+MATURE_DELAY,d,'mature') for d in DECISIONS]))

def path(source,d):
    if d not in DECISIONS or source not in HOSTS:raise Stop('scope')
    if source=='tiingo':
        return '/tiingo/equity/intraday/DIA/prices?'+urlencode(dict(startDate=DAY,resampleFreq='1min',afterHours='false',forceFill='false',columns='open,high,low,close,volume'))
    return '/v2/stocks/bars?'+urlencode(dict(symbols='DIA',timeframe='1Min',start=(d-16*M).isoformat(),
        end=(d-M).isoformat(),limit=100,adjustment='raw',feed=source,sort='asc'))

def normalize(source,payload,d,received):
    """Strict provider schema; retain only the two endpoints for each label hypothesis."""
    if source=='tiingo':
        rows=payload;key='date';keys=('open','high','low','close','volume')
        allowed=set((d-16*M,d-15*M,d-M,d))
        if not isinstance(rows,list) or len(rows)>390:raise Stop('tiingo_shape')
    else:
        if not isinstance(payload,dict) or payload.get('next_page_token') not in (None,''):raise Stop('alpaca_pagination')
        bm=payload.get('bars')
        if not isinstance(bm,dict) or set(bm)-{'DIA'}:raise Stop('alpaca_shape')
        rows=bm.get('DIA',[]);key='t';keys=('o','h','l','c','v');allowed={d-16*M,d-M}
        if not isinstance(rows,list) or len(rows)>16:raise Stop('alpaca_rows')
    out={};seen=set()
    for r in rows:
        if not isinstance(r,dict):raise Stop('bar_shape')
        try:t=timestamp(r[key])
        except (KeyError,ValueError,TypeError):raise Stop('bar_timestamp') from None
        if t.second or t.microsecond or t in seen or t>received or not OPEN<=t<CLOSE:
            raise Stop('bar_timestamp_or_duplicate')
        if source!='tiingo' and not d-16*M<=t<=d-M:raise Stop('alpaca_window')
        seen.add(t)
        if t in allowed:out[t]={k:r.get(v) for k,v in zip(('o','h','l','c','v'),keys)}
    return out

class Reader:
    def __init__(self,token,key,secret,clock=now,connect=http.client.HTTPSConnection):
        if not all(isinstance(x,str) and 0<len(x)<=4096 and all(33<=ord(z)<=126 for z in x) for x in (token,key,secret)):
            raise Stop('credential_missing_or_invalid')
        self._headers={'tiingo':{'Authorization':'Token '+token},
            'iex':{'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret},
            'sip':{'APCA-API-KEY-ID':key,'APCA-API-SECRET-KEY':secret}}
        self.clock=clock;self.connect=connect;self.events=[];self.used=set()
    def read(self,source,d,phase):
        if source not in HOSTS or d not in DECISIONS or phase not in ('live','mature') or (source,phase) not in (('tiingo','live'),('iex','live'),('tiingo','mature'),('sip','mature')):
            raise Stop('scope')
        k=(source,d,phase)
        if k in self.used or len(self.used)>=28:raise Stop('request_budget')
        base=d if phase=='live' else d+MATURE_DELAY
        req=self.clock()
        if not base<=req<base+(2*S if phase=='live' else 10*S):raise Stop('missed_fixed_request_window')
        self.used.add(k)
        ev=dict(source=source,phase=phase,decision=d.isoformat(),requested_at=req.isoformat(),received_at=None,http_status=None,result='unavailable',decoded_bytes=0)
        self.events.append(ev)
        conn=None
        try:
            conn=self.connect(HOSTS[source],timeout=4 if phase=='live' else 10,context=ssl.create_default_context())
            h=dict(self._headers[source],Accept='application/json',**{'Accept-Encoding':'identity','User-Agent':'Bot2-readonly-data-quality/1'})
            conn.request('GET',path(source,d),headers=h)
            response=conn.getresponse();ev['http_status']=response.status
            if response.status!=200:raise Stop('http_'+str(response.status))
            body=response.read(MAX_BYTES+1);ev['decoded_bytes']=len(body)
            if len(body)>MAX_BYTES:raise Stop('response_size')
            payload=json.loads(body,object_pairs_hook=unique,parse_constant=bad_constant)
            rec=self.clock()
            rows=normalize(source,payload,d,rec)
            ev['result']='receipt'
            return dict(source=source,symbol='DIA',requested_at=req,received_at=rec,rows=rows)
        except Stop:raise
        except Exception:raise Stop('transport_json_or_schema_failure') from None
        finally:
            ev['received_at']=self.clock().isoformat()
            if conn is not None:conn.close()

def revision(first,later,d,a,mode):
    """Both receipts independent; compare only exact candidate endpoint rows."""
    x,xs,xp=_pair(first,'tiingo',d,mode,d+5*S)
    y,ys,yp=_pair(later,'tiingo',d,mode,a)
    shift=M if mode=='close' else 0*M
    cov=[]
    for t in (d-16*M+shift,d-M+shift):
        row=first['rows'].get(t)
        cov.append('positive' if _valid(row) else 'explicit_zero' if _valid(row,zero=True) and row.get('v')==0 else 'unavailable_or_invalid')
    return dict(first_status=xs,later_status=ys,first_endpoint_volume_states=cov,
        prices_stable=None if x is None or y is None else all(abs(p-q)<=TOL for p,q in zip(xp,yp)),
        direction_stable=None if x is None or y is None else x==y)

def run(token,key,secret,clock=now,sleeper=time.sleep,connect=http.client.HTTPSConnection):
    summary=dict(schema='bot2_tiingo_dia_live_v1',session_date=DAY,status='unavailable',failure=None,
        expected_decisions=7,completed_decisions=0,rows=[],request_events=[],request_count=0,
        raw_data_retained=False,orders_submitted=0,execution_admitted=False,full_sip_equivalent=False)
    reader=None
    try:
        if not LAUNCH<=clock()<FIRST-5*S:raise Stop('outside_authorized_launch_window')
        reader=Reader(token,key,secret,clock,connect)
        pending={}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for anchor,d,phase in event_plan():
                wait=(anchor-clock()).total_seconds()
                if wait>0:sleeper(wait)
                other='iex' if phase=='live' else 'sip'
                tf=pool.submit(reader.read,'tiingo',d,phase)
                af=pool.submit(reader.read,other,d,phase)
                t,r=tf.result(),af.result()
                if phase=='live':pending[d]=(t,r)
                else:
                    first,iex=pending.pop(d)
                    audit=clock()+timedelta(microseconds=1)
                    review=review_decision(d,iex,first,r,audit)
                    for mode in ('open','close'):
                        review['labels'][mode]['repeat']=revision(first,t,d,audit,mode)
                    summary['rows'].append(review)
                    summary['completed_decisions']+=1
        summary['status']='completed_diagnostic'
    except Stop as e:summary['failure']=str(e)
    except Exception:summary['failure']='unexpected_pilot_failure'
    finally:
        if reader is not None:
            summary['request_events']=sorted(reader.events,key=lambda x:(x['requested_at'],x['source']))
            summary['request_count']=len(reader.events)
    return summary

if __name__=='__main__':
    if os.environ.get(GATE)!='1' or os.environ.get('INTRADAY_PAPER_ORDERS')!='0':raise SystemExit('unauthorized')
    out=run(os.environ.get('TIINGO_API_TOKEN'),os.environ.get('ALPACA_INTRADAY_API_KEY'),os.environ.get('ALPACA_INTRADAY_API_SECRET'))
    print(json.dumps(out,sort_keys=True,allow_nan=False))
