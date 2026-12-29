"""One separately authorized Dec29 recovery smoke test, quote-only.
Prior dispatch 52562076716 failed capture. Owner approved one distinct
34-unit diagnostic, conditional on account subscription quota restored to 0.
No orders, retries, raw-data persistence, other-session modifications or fees.
"""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import re
import secrets
import sys
import time

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from websockets.protocol import State
from bot2_moomoo_appkey import QuotePilot, _QuoteRequest, _REQUESTS, PilotError
from bot2_moomoo_readonly import BENCHMARKS, code, snapshot_requests, permission_receipt
from bot2_moomoo_pilot_run import quota_receipt, _safe_error
from bot2_ranked_data_challenger import batches, select_snapshot_pool, stream_plan
from bot2_moomoo_stream_pilot import DAY, NY, auth_frame, verified_frozen, _receive, _send, _safe_socket, now
from bot2_moomoo_stream_review import _rosters
from bot2_moomoo_bounded_review import BoundedReview, benchmark_book_plan, PUSH_TYPES, M
from bot2_moomoo_incident_recovery import cleanup_ack_review, cleanup_gate
from bot2_moomoo_bar_stability import review as stability_review, QUERY

ORIGINAL_RUN = '52562076716'
FROZEN_ARTIFACT = 18139190455
FROZEN_RUN = 52506447233
FROZEN_HASH = 'bdb0c480706a839fc8dc8386ecc4986eba7132346ce94e4ee01f596a9c5e653f'
REST_MAX = 15
STREAM_SECONDS = 420
ACK_SECONDS = 20
ACK_FRAMES = 50_000
ACK_BYTES = 256*1024**2
TOTAL_SECONDS = 720
ZERO_QUOTA = dict(status='verified',total=300,used=0,remaining=300)


class RecoveryREST(QuotePilot):
    _minimum_interval_seconds = 1.25

    def __init__(self,appkey,key,plan,*,provider_quote_only_verified=False):
        super().__init__(appkey,key,provider_quote_only_verified=provider_quote_only_verified)
        if plan['session']!=DAY.isoformat():raise ValueError('wrong plan date')
        self._requests={k:_REQUESTS[k] for k in ('permissions','history_quota','subscription_quota')}
        self._requests.update(after_history=_REQUESTS['history_quota'],after_subscription=_REQUESTS['subscription_quota'])
        for i,names in enumerate(batches(plan)):
            if names:
                p=snapshot_requests(names)[0]
                self._requests['snapshot_'+str(i)]=_QuoteRequest('POST',p['path'],body=json.dumps(p['body'],separators=(',',':')).encode())
        for r in (1,2):
            for s in BENCHMARKS:
                self._requests[f'kline_{r}_{s}']=_QuoteRequest('GET',f'/api/v1.0/quote/{code(s)}/cur-kline',
                    'num=20&ktype=1&autype=0&extended_time=0')
        if len(self._requests)>REST_MAX:raise ValueError('request budget mismatch')


def _frames(sock, monotonic, deadline):
    """Bound time even on high-rate in-flight data; never retain a frame list."""
    while monotonic()<deadline:
        try:f,n=_receive(sock,min(2,max(.001,deadline-monotonic())))
        except TimeoutError:continue
        if monotonic()>=deadline:return
        yield f,n


def _ack(sock,kind,monotonic,hard_deadline):
    n=b=0
    for f,size in _frames(sock,monotonic,min(hard_deadline,monotonic()+ACK_SECONDS)):
        n+=1;b+=size
        if n>ACK_FRAMES or b>ACK_BYTES:raise PilotError('stream_ack_budget')
        if 'ret_code' in f and (type(f['ret_code']) is not int or f['ret_code']!=0):
            raise PilotError('stream_business_error')
        if kind=='auth':
            if f.get('id')=='bot2-auth' and isinstance(f.get('session_id'),str) and f['session_id'] and type(f.get('server_time')) is int and f['server_time']>0:
                return dict(frames=n,wire_bytes=b)
        else:
            d=f.get('data')
            if type(f.get('ret_code')) is int and f['ret_code']==0 and isinstance(d,dict) and d.get('id')==kind and type(d.get('code')) is int and d['code']==0:
                if f.get('skipped',[])!=[]:raise PilotError('stream_partial_subscription')
                return dict(frames=n,wire_bytes=b)
        if f.get('type') not in PUSH_TYPES:raise PilotError('stream_unexpected_ack')
    raise PilotError('stream_ack_timeout')


def _reason(exc):
    if isinstance(exc,PilotError) and str(exc) in ('stream_hard_timeout','stream_market_closed','stream_clock_regression',
            'stream_ack_budget','stream_business_error','stream_partial_subscription','stream_unexpected_ack',
            'stream_ack_timeout','stream_frame_size','stream_invalid_frame','stream_connection_not_open'):
        return str(exc)
    return 'transport_or_internal_error'


def observe(appkey,key,proposal,o,c,*,open_socket=_safe_socket,clock=now,monotonic=time.monotonic):
    bars,books=_rosters(proposal)
    if len(bars)!=30 or tuple(books)!=tuple(BENCHMARKS) or proposal['allocated']!=34:
        raise ValueError('recovery scope must be 30 bars and four benchmark books')
    out=dict(status='not_started',allocated_planned=34,auth_confirmed=False,subscription_confirmed=False,
             cleanup_ack=False,connection_closed=False,window_minutes=5,tail_seconds=15)
    sock=reducer=None;authenticated=False;completed=False
    deadline=monotonic()+STREAM_SECONDS
    def guard():
        if monotonic()>=deadline:raise PilotError('stream_hard_timeout')
        t=clock()
        if not o<=t<c:raise PilotError('stream_market_closed')
        return t
    try:
        guard();sock=open_socket();guard()
        f=auth_frame(appkey,key,int(clock().timestamp()*1000),secrets.token_hex(16))
        _send(sock,f);del f
        out['auth_ack_traffic']=_ack(sock,'auth',monotonic,deadline);authenticated=True;out['auth_confirmed']=True
        guard()
        _send(sock,dict(id='bot2-subscribe',action='subscribe',kline=proposal['kline'],order_book=proposal['order_book']))
        out['subscribe_ack_traffic']=_ack(sock,'bot2-subscribe',monotonic,deadline)
        out['subscription_confirmed']=True
        a=guard();start=a.replace(second=0,microsecond=0)+M
        reducer=BoundedReview(proposal,o,c,start)
        if reducer.tail>c-M:raise PilotError('stream_market_closed')
        prev=a
        while True:
            if getattr(sock,'state',None)!=State.OPEN:raise PilotError('stream_connection_not_open')
            t=guard()
            if t<prev:raise PilotError('stream_clock_regression')
            prev=t
            if t>=reducer.tail:
                reducer.tick(t);completed=True;break
            # No data is not evidence of prices, but a healthy socket timer
            # still permits recording the actual elapsed observation horizon.
            reducer.tick(t)
            try:f,size=_receive(sock,min(2,max(.001,(reducer.tail-t).total_seconds()),max(.001,deadline-monotonic())))
            except TimeoutError:continue
            a=guard()
            if a<prev:raise PilotError('stream_clock_regression')
            prev=a
            if a>=reducer.tail:
                out['excluded_tail_frame_bytes']=size
                if getattr(sock,'state',None)!=State.OPEN:raise PilotError('stream_connection_not_open')
                reducer.tick(a);completed=True;break
            if not reducer.ingest(a,f,size):break
            del f
        out['status']='completed_diagnostic_only' if completed else 'stream_stopped_or_incomplete'
    except Exception as exc:
        out['status']='stream_stopped_or_incomplete';out['stop_cause']=_reason(exc)
    finally:
        if reducer is not None:
            try:
                why=None if completed else (
                    'clock_regression' if out.get('stop_cause')=='stream_clock_regression' else
                    'hard_timeout' if out.get('stop_cause')=='stream_hard_timeout' else 'transport_lost')
                out['receipt']=reducer.finish(clock(),transport_continuity_attested=completed,reason=why)
                if out['receipt']['status']!='completed_diagnostic_only':out['status']='stream_stopped_or_incomplete'
            except Exception:
                out['status']='stream_receipt_unavailable';reducer=None
        if sock is not None:
            if authenticated:
                try:
                    _send(sock,dict(id='bot2-remove-own-session',action='remove_session'))
                    out['cleanup']=cleanup_ack_review(_frames(sock,monotonic,monotonic()+ACK_SECONDS))
                    out['cleanup_ack']=out['cleanup']['own_session_ack']
                except Exception:
                    out['cleanup']=dict(status='cleanup_transport_or_internal_error',own_session_ack=False)
            try:sock.close();out['connection_closed']=True
            except Exception:pass
    return out,reducer


def collect(rest,appkey,key,plan,meta,*,clock=now,monotonic=time.monotonic,sleep=time.sleep,observer=observe):
    start=clock();o=datetime.fromisoformat(plan['opening']);c=datetime.fromisoformat(plan['closing'])
    deadline=monotonic()+TOTAL_SECONDS
    out=dict(schema='bot2_moomoo_recovery_stream_pilot_v1',mode='READ_ONLY_DATA_DIAGNOSTIC',session=DAY.isoformat(),
             started_at=start.isoformat(),orders_submitted=0,admitted_for_execution=False,
             previous_run=int(ORIGINAL_RUN),previous_cleanup_ack_verified=False,
             frozen_artifact=meta['artifact_id'],frozen_archive_sha256=meta['archive_sha256'],
             snapshot_id=plan['snapshot_id'],ranked_sha256=plan['ranked_sha256'],eligible_sha256=plan['eligible_sha256'],
             rest_max=REST_MAX,rest_attempted=0,rest_successful=0,rest_receipts=[],status='not_started')
    before_history=before_sub=None;stream_started=False;reducer=None
    def check(t):
        if monotonic()>=deadline or not start<=t<c or t.astimezone(NY).date()!=DAY:
            raise PilotError('regular_window_or_deadline')
    def read(name):
        t=clock();check(t)
        if out['rest_attempted']>=REST_MAX:raise PilotError('request_budget')
        out['rest_attempted']+=1
        try:x=rest.read(name)
        except Exception as exc:
            out['failed_request']=name;out['rest_failure_reason']=_safe_error(exc);raise
        a=clock();check(a)
        if a<t:raise PilotError('clock_regression')
        out['rest_successful']+=1;out['rest_receipts'].append(dict(name=name,requested_at=t.isoformat(),received_at=a.isoformat()))
        return x,t,a
    def wait_until(t):
        a=clock();check(a)
        while a<t:
            sleep(min(5,(t-a).total_seconds(),max(.001,deadline-monotonic())))
            a=clock();check(a)
    try:
        if not o+M<=start<c-12*M:
            out['status']='outside_authorized_regular_window';return out
        # FIRST and only request if previous quota isn't fully restored.
        p,_,_=read('subscription_quota');before_sub=quota_receipt(p);out['subscription_before']=before_sub
        out['previous_quota_restored']=before_sub==ZERO_QUOTA
        if not out['previous_quota_restored']:
            out['status']='previous_quota_not_restored';return out
        p,_,_=read('permissions');out['permissions']=permission_receipt(p)
        if (out['permissions']['status']!='granted' or out['permissions'].get('us_stock_level')!='LV3'
            or out['permissions'].get('nasdaq_totalview') is not True or out['permissions'].get('arca') is not True):
            out['status']='us_lv3_or_venue_permission_unverified';return out
        p,_,_=read('history_quota');before_history=quota_receipt(p,history=True);out['history_before']=before_history
        if before_history.get('status')!='verified' or before_history.get('total')!=300:
            out['status']='history_quota_unverified';return out
        batch_list=batches(plan);receipts=[]
        p,_,a=read('snapshot_0');receipts.append(dict(requested=batch_list[0],received_at=a.isoformat(),payload=p))
        selected=select_snapshot_pool(plan,receipts,clock())
        if selected['need_reserve']:
            p,_,a=read('snapshot_1');receipts.append(dict(requested=batch_list[1],received_at=a.isoformat(),payload=p))
            selected=select_snapshot_pool(plan,receipts,clock())
        del p,receipts
        out['selection']={k:v for k,v in selected.items() if k!='selected'}
        proposal=stream_plan(plan,selected,before_sub['remaining'],stage=26)
        if proposal.get('status')!='proposal_only' or proposal.get('stock_minute_count')!=26 or proposal.get('allocated')!=60:
            out['status']='insufficient_benchmark_context_or_pilot_roster';return out
        proposal=benchmark_book_plan(proposal)
        out['subscription_proposal']={k:v for k,v in proposal.items() if k not in ('kline','order_book')}
        out['original_cohort_overlap']=len(set(plan['original_cohort'])&{s['symbol'][3:] for s in proposal['kline']})
        if clock()>=c-10*M:
            out['status']='insufficient_regular_window';return out
        stream_started=True
        try:
            out['stream'],reducer=observer(appkey,key,proposal,o,c,clock=clock,monotonic=monotonic)
        finally:
            # Quota checks even after failed observation, never another stream.
            try:
                p,_,_=read('after_subscription');out['subscription_after']=quota_receipt(p)
                p,_,_=read('after_history');out['history_after']=quota_receipt(p,history=True)
                s=out.get('stream',{})
                out['cleanup_gate']=cleanup_gate(before_sub,out['subscription_after'],
                    own_session_ack=s.get('cleanup_ack'),connection_closed=s.get('connection_closed'))
                out['quota_release_verified']=out['cleanup_gate']['quota_restored'] and out['history_after']==before_history
            except Exception:out['quota_release_verified']=False
        if not out['quota_release_verified'] or not out.get('cleanup_gate',{}).get('cleanup_confirmed'):
            out['status']='quota_reconciliation_required';return out
        if reducer is None or out['stream']['status']!='completed_diagnostic_only':
            out['status']='stream_stopped_or_incomplete';return out
        # Two separately observed later rounds. No same-response reuse.
        first=[];second=[]
        wait_until(reducer.end+M)
        for sym in BENCHMARKS:
            p,t,a=read('kline_1_'+sym)
            first.append(dict(symbol=sym,query=dict(QUERY),requested_at=t.isoformat(),received_at=a.isoformat(),payload=p))
        wait_until(a+M)
        for sym in BENCHMARKS:
            p,t,a=read('kline_2_'+sym)
            second.append(dict(symbol=sym,query=dict(QUERY),requested_at=t.isoformat(),received_at=a.isoformat(),payload=p))
        out['benchmark_stability']=stability_review(reducer,first,second,receipts_attested=True)
        del p,first,second
        out['status']='completed_recovery_diagnostic_only'
    except Exception:
        out['status']=('previous_quota_unavailable' if before_sub is None else
            'reference_or_pilot_stopped_or_unavailable' if not stream_started or out.get('quota_release_verified') else 'quota_reconciliation_required')
    finally:
        out['finished_at']=clock().isoformat()
    return out


def main():
    out=dict(schema='bot2_moomoo_recovery_stream_pilot_v1',mode='READ_ONLY_DATA_DIAGNOSTIC',
             orders_submitted=0,admitted_for_execution=False,status='runner_gate_blocked')
    if (os.getenv('BOT2_MOOMOO_RECOVERY_AUTHORIZED')=='1' and os.getenv('GITHUB_REF')=='refs/heads/bot2/read-only-launch-validation'
        and os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('GITHUB_RUN_ATTEMPT')=='1' and os.getenv('GITHUB_ACTOR')=='sjar1'
        and re.fullmatch(r'[0-9]+',os.getenv('GITHUB_RUN_ID','')) and os.getenv('GITHUB_RUN_ID')!=ORIGINAL_RUN):
        try:
            raw=Path(sys.argv[1]).read_bytes();meta=json.loads(Path(sys.argv[2]).read_text())
            if (meta.get('artifact_id'),meta.get('run_id'),meta.get('archive_sha256'))!=(FROZEN_ARTIFACT,FROZEN_RUN,FROZEN_HASH):
                raise ValueError('wrong exact prior-only frozen artifact')
            plan=verified_frozen(raw,meta);del raw
            appkey=os.environ.pop('MOOMOO_APPKEY_ID');pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise PilotError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            r=RecoveryREST(appkey,key,plan,provider_quote_only_verified=True)
            out=collect(r,appkey,key,plan,meta);del appkey,key,r
        except Exception:out['status']='credential_or_verified_roster_initialization_failed'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))


if __name__=='__main__':main()
