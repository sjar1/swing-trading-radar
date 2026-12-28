"""Single authorized Dec29 data-only Moomoo quote-push pilot.

Maximum seven paced REST queries, one TLS quote WebSocket, 60 temporary
subscription units for 26 ranked stocks plus four benchmarks. Five full
regular-session minutes after successful subscription, up to one minute
alignment warmup, no reconnect or automatic retry. Provider cleanup is checked
against preflight quota. No trading API, credential/log/raw data retention.
"""
import base64
from datetime import date,datetime,timedelta,timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import secrets
import ssl
import sys
import time
from zoneinfo import ZoneInfo

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from websockets.sync.client import connect

from bot2_moomoo_appkey import QuotePilot,_QuoteRequest,_REQUESTS,PilotError
from bot2_moomoo_readonly import snapshot_requests,permission_receipt
from bot2_moomoo_pilot_run import quota_receipt
from bot2_ranked_data_challenger import freeze,batches,select_snapshot_pool,stream_plan
from bot2_moomoo_stream_review import review_stream,MAX_FRAMES,_rosters

DAY=date(2026,12,29)
NY=ZoneInfo('America/New_York')
PRIOR=['2026-12-'+x for x in ('07','08','09','10','11','14','15','16','17','18','21','22','23','28')]
WS_URL='wss://webapi-quote.moomoo.com/ws'
REST_MAX=7
MAX_WIRE_BYTES=2*1024*1024
MAX_WINDOW_BYTES=32*1024*1024
M=timedelta(minutes=1)


def now():return datetime.now(timezone.utc)


def verified_frozen(raw,meta):
    if (not isinstance(meta,dict) or meta.get('session')!=DAY.isoformat() or
        hashlib.sha256(raw).hexdigest()!=meta.get('session_sha256') or
        not re.fullmatch(r'[a-f0-9]{64}',meta.get('archive_sha256','')) or
        not str(meta.get('artifact_id','')).isdigit() or not str(meta.get('run_id','')).isdigit()):
        raise ValueError('unverified frozen artifact receipt')
    s=json.loads(raw)
    if s['window']['date']!=DAY.isoformat():raise ValueError('wrong frozen session')
    return freeze(s,meta['published_at'],PRIOR)


def auth_frame(appkey,key,timestamp_ms,nonce):
    if (not isinstance(key,Ed25519PrivateKey) or not re.fullmatch(r'[a-fA-F0-9]{32}',appkey) or
        type(timestamp_ms) is not int or timestamp_ms<=0 or not re.fullmatch(r'[a-f0-9]{32}',nonce)):
        raise PilotError('invalid_stream_auth')
    # Quote WebSocket signature is distinct from REST per official docs.
    signed=f'{timestamp_ms}\n{nonce}\nWEBSOCKET\nws/auth'.encode('ascii')
    return dict(id='bot2-auth',action='auth',data=dict(auth_type='appkey',credential_id=appkey,
                authorization=base64.b64encode(key.sign(signed)).decode('ascii'),
                timestamp_ms=timestamp_ms,nonce=nonce))


class StreamREST(QuotePilot):
    _minimum_interval_seconds=1.25
    def __init__(self,appkey,key,plan,*,provider_quote_only_verified=False):
        super().__init__(appkey,key,provider_quote_only_verified=provider_quote_only_verified)
        if plan['session']!=DAY.isoformat():raise ValueError('wrong pilot plan date')
        self._requests={k:_REQUESTS[k] for k in ('permissions','history_quota','subscription_quota')}
        self._requests.update(after_history=_REQUESTS['history_quota'],after_subscription=_REQUESTS['subscription_quota'])
        for i,names in enumerate(batches(plan)):
            if names:
                p=snapshot_requests(names)[0]
                self._requests['snapshot_'+str(i)]=_QuoteRequest('POST',p['path'],body=json.dumps(p['body'],separators=(',',':')).encode())
        if len(self._requests)>REST_MAX:raise ValueError('request budget mismatch')


def _safe_socket():
    # Synchronous connect in pinned websockets 16.0, direct fixed TLS hostname,
    # no arbitrary host/path, no HTTP redirect follow, no debug/raw auth logs.
    logger=logging.getLogger('bot2.moomoo.quote.ws')
    logger.disabled=True;logger.propagate=False
    return connect(WS_URL,ssl=ssl.create_default_context(),proxy=None,open_timeout=10,
                   ping_interval=20,ping_timeout=10,close_timeout=3,max_size=MAX_WIRE_BYTES,
                   max_queue=32,compression=None,logger=logger)


def _send(sock,frame):sock.send(json.dumps(frame,separators=(',',':')))


def _receive(sock,timeout):
    raw=sock.recv(timeout=timeout)
    if not isinstance(raw,(str,bytes)):raise PilotError('stream_frame_size')
    size=len(raw if isinstance(raw,bytes) else raw.encode('utf-8'))
    if size>MAX_WIRE_BYTES:raise PilotError('stream_frame_size')
    value=json.loads(raw)
    if not isinstance(value,dict):raise PilotError('stream_invalid_frame')
    return value,size


def _await_ack(sock,kind,monotonic):
    deadline=monotonic()+10
    for _ in range(2000):
        remaining=deadline-monotonic()
        if remaining<=0:raise PilotError('stream_ack_timeout')
        f,_=_receive(sock,remaining)
        if 'ret_code' in f and (type(f['ret_code']) is not int or f['ret_code']!=0):
            raise PilotError('stream_business_error')
        if kind=='auth':
            if f.get('id')=='bot2-auth' and isinstance(f.get('session_id'),str) and f['session_id'] and type(f.get('server_time')) is int and f['server_time']>0:
                return
        else:
            data=f.get('data')
            if (type(f.get('ret_code')) is int and f['ret_code']==0 and isinstance(data,dict) and data.get('id')==kind and type(data.get('code')) is int and data['code']==0):
                skipped=f.get('skipped',[])
                if not isinstance(skipped,list) or skipped:raise PilotError('stream_partial_subscription')
                return
        if f.get('type') not in ('KLINE','ORDER_BOOK','MARKET_STATE','QUOTE','TICKER','BROKER_QUEUE'):
            raise PilotError('stream_unexpected_ack')
    raise PilotError('stream_ack_frame_limit')


def observe(appkey,key,proposal,o,c,*,open_socket=_safe_socket,clock=now,monotonic=time.monotonic):
    bars,books=_rosters(proposal)
    if len(bars)>30 or len(books)>30 or proposal['allocated']>60:raise ValueError('pilot exceeds 60 units')
    out=dict(status='not_started',allocated_planned=proposal['allocated'],auth_confirmed=False,
             subscription_confirmed=False,cleanup_ack=False,connection_closed=False,frames_received=0,
             warmup_frames=0,observed_wire_bytes=0,window_minutes=5)
    sock=None;frames=[];start=end=None;authenticated=False
    deadline=monotonic()+420
    def remaining():
        if monotonic()>=deadline:raise PilotError('stream_hard_timeout')
        if clock()>=c:raise PilotError('stream_market_closed')
    try:
        remaining();sock=open_socket();remaining()
        frame=auth_frame(appkey,key,int(clock().timestamp()*1000),secrets.token_hex(16))
        _send(sock,frame);del frame
        _await_ack(sock,'auth',monotonic);authenticated=True;out['auth_confirmed']=True
        remaining()
        _send(sock,dict(id='bot2-subscribe',action='subscribe',kline=proposal['kline'],order_book=proposal['order_book']))
        _await_ack(sock,'bot2-subscribe',monotonic);out['subscription_confirmed']=True
        a=clock()
        if a<o or a>=c:raise PilotError('stream_market_closed')
        start=a.replace(second=0,microsecond=0)+M;end=start+5*M
        if end>c:raise PilotError('stream_insufficient_regular_window')
        out.update(observation_start=start.isoformat(),observation_end=end.isoformat())
        prev=a
        while True:
            t=clock()
            if t<prev:raise PilotError('stream_clock_regression')
            prev=t
            if t>=end:break
            remaining()
            try:f,size=_receive(sock,min(5,max(0.001,(end-t).total_seconds())))
            except TimeoutError:continue
            t=clock()
            if t<prev:raise PilotError('stream_clock_regression')
            prev=t
            if 'ret_code' in f and (type(f['ret_code']) is not int or f['ret_code']!=0):
                raise PilotError('stream_business_error')
            if t>=end:break
            if t<start:
                out['warmup_frames']+=1
                if out['warmup_frames']>MAX_FRAMES:raise PilotError('stream_frame_limit')
                continue
            out['frames_received']+=1;out['observed_wire_bytes']+=size
            if len(frames)>=MAX_FRAMES or out['observed_wire_bytes']>MAX_WINDOW_BYTES:
                raise PilotError('stream_capture_limit')
            # Raw frames in memory only; no account/session IDs logged.
            frames.append(dict(received_at=t.isoformat(),frame=f))
        out['status']='completed_diagnostic_only'
    except Exception:
        out['status']='stream_stopped_or_incomplete'
    finally:
        if sock is not None:
            if authenticated:
                try:
                    _send(sock,dict(id='bot2-remove-own-session',action='remove_session'))
                    _await_ack(sock,'bot2-remove-own-session',monotonic);out['cleanup_ack']=True
                except Exception:pass
            try:sock.close();out['connection_closed']=True
            except Exception:pass
        if start is not None and end is not None and end<=c:
            try:
                out['receipt']=review_stream(proposal,frames,o,c,start,end)
                out['minute_boundary_receipts']=[review_stream(proposal,
                    [f for f in frames if datetime.fromisoformat(f['received_at'])<start+i*M],
                    o,c,start,start+i*M) for i in range(1,6)]
            except Exception:out['status']='stream_receipt_unavailable'
        frames.clear()
    return out


def collect(rest,appkey,key,plan,meta,*,clock=now,observer=observe):
    start=clock();o=datetime.fromisoformat(plan['opening']);c=datetime.fromisoformat(plan['closing'])
    out=dict(schema='bot2_moomoo_ranked_stream_pilot_v1',mode='READ_ONLY_DATA_DIAGNOSTIC',session=DAY.isoformat(),
             started_at=start.isoformat(),orders_submitted=0,admitted_for_execution=False,
             frozen_artifact=meta['artifact_id'],frozen_archive_sha256=meta['archive_sha256'],
             snapshot_id=plan['snapshot_id'],ranked_sha256=plan['ranked_sha256'],eligible_sha256=plan['eligible_sha256'],
             rest_max=REST_MAX,rest_attempted=0,rest_successful=0,status='not_started')
    if not o+M<=start<c-8*M:
        out['status']='outside_authorized_regular_window';return out
    before_history=before_sub=None;stream_started=False
    def read(name):
        if out['rest_attempted']>=REST_MAX:raise PilotError('request_budget')
        out['rest_attempted']+=1;v=rest.read(name);a=clock();out['rest_successful']+=1
        if a<start or a.astimezone(NY).date()!=DAY:raise PilotError('clock_or_session_changed')
        return v,a
    try:
        p,_=read('permissions');out['permissions']=permission_receipt(p)
        if out['permissions']['status']!='granted' or out['permissions'].get('us_stock_level')!='LV3':
            out['status']='us_lv3_unverified';return out
        p,_=read('history_quota');before_history=quota_receipt(p,history=True);out['history_before']=before_history
        p,_=read('subscription_quota');before_sub=quota_receipt(p);out['subscription_before']=before_sub
        if before_history['status']!='verified' or before_sub['status']!='verified' or before_sub['total']!=300 or before_sub['remaining']<76:
            out['status']='quota_or_headroom_unverified';return out
        batch_list=batches(plan);receipts=[]
        p,a=read('snapshot_0');receipts.append(dict(requested=batch_list[0],received_at=a.isoformat(),payload=p))
        selected=select_snapshot_pool(plan,receipts,clock())
        if selected['need_reserve']:
            p,a=read('snapshot_1');receipts.append(dict(requested=batch_list[1],received_at=a.isoformat(),payload=p))
            selected=select_snapshot_pool(plan,receipts,clock())
        del p,receipts
        # Persist counts and digest, not symbols or raw prices.
        out['selection']={k:v for k,v in selected.items() if k!='selected'}
        proposal=stream_plan(plan,selected,before_sub['remaining'],stage=26)
        if proposal.get('status')!='proposal_only' or proposal.get('stock_minute_count')!=26 or proposal.get('stock_book_count')!=26 or proposal.get('allocated')!=60:
            out['status']='insufficient_benchmark_context_or_pilot_roster';return out
        out['subscription_proposal']={k:v for k,v in proposal.items() if k not in ('kline','order_book')}
        if clock()>=c-7*M:out['status']='insufficient_regular_window';return out
        stream_started=True;out['stream']=observer(appkey,key,proposal,o,c)
        out['status']=out['stream']['status']
    except Exception:
        out['status']='pilot_stopped_or_unavailable'
    finally:
        if stream_started:
            try:
                p,_=read('after_subscription');out['subscription_after']=quota_receipt(p)
                p,_=read('after_history');out['history_after']=quota_receipt(p,history=True)
                out['quota_release_verified']=out['subscription_after']==before_sub and out['history_after']==before_history
            except Exception:out['quota_release_verified']=False
            if not out.get('quota_release_verified'):out['status']='quota_reconciliation_required'
        out['finished_at']=clock().isoformat()
    return out


def main():
    out=dict(schema='bot2_moomoo_ranked_stream_pilot_v1',mode='READ_ONLY_DATA_DIAGNOSTIC',orders_submitted=0,admitted_for_execution=False,status='runner_gate_blocked')
    if (os.getenv('BOT2_MOOMOO_STREAM_AUTHORIZED')=='1' and os.getenv('GITHUB_REF')=='refs/heads/bot2/read-only-launch-validation'
        and os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('GITHUB_RUN_ATTEMPT')=='1' and os.getenv('GITHUB_ACTOR')=='sjar1'):
        try:
            raw=Path(sys.argv[1]).read_bytes();meta=json.loads(Path(sys.argv[2]).read_text())
            plan=verified_frozen(raw,meta);del raw
            appkey=os.environ.pop('MOOMOO_APPKEY_ID');pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise PilotError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            rest=StreamREST(appkey,key,plan,provider_quote_only_verified=True)
            out=collect(rest,appkey,key,plan,meta);del appkey,key,rest
        except Exception:out['status']='credential_or_verified_roster_initialization_failed'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))


if __name__=='__main__':main()
