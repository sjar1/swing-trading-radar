"""Finite transport for the proposed *isolated* two-feed pilot.

Not a runner or workflow. No credentials acquired or stored here. Nothing
connects without a separately approved caller constructing the two clients
with existing verified quote/data-only credentials. Only fixed quote/data
endpoints, immutable plan roster, no order path, retries, redirect or raw log.
"""
import http.client,json,re,ssl,threading
from urllib.parse import urlencode
from datetime import timedelta
from bot2_moomoo_appkey import QuotePilot,_QuoteRequest,_REQUESTS,PilotError
from bot2_joint_context_pilot import plan,_scope,M,S
from bot2_moomoo_readonly import code

MAX_BYTES=2*1024*1024
DIA_QUERY='num=370&ktype=1&autype=0&extended_time=0'

class JointMoomoo(QuotePilot):
    _minimum_interval_seconds=1.25
    def __init__(self,appkey,key,snapshot,published,prior_dates,decision,*,provider_quote_only_verified=False):
        p=plan(snapshot,published,prior_dates,decision)
        super().__init__(appkey,key,provider_quote_only_verified=provider_quote_only_verified)
        self._requests={r['name']:_QuoteRequest('POST',r['path'],body=json.dumps(
            r['body'],separators=(',',':')).encode('utf-8')) for r in p['moomoo_posts']}
        self._requests.update({k:_REQUESTS['subscription_quota'] for k in ('quota_before','quota_after')})
        self._requests.update({k:_QuoteRequest('GET',f'/api/v1.0/quote/{code("DIA")}/cur-kline',DIA_QUERY)
                               for k in ('dia_first','dia_later')})
        if len(self._requests)!=8:raise ValueError('invalid finite request plan')

class JointAlpaca:
    """Read-only GET wrapper, at most 28 requests with three concurrent calls.

    The sole dynamic query value is the second page token actually returned
    by the first complete DIA trade request. It is encoded as a parameter,
    not a URL. The second page may still be truncated; the reducer rejects it.
    """
    def __init__(self,key,secret,snapshot,published,prior_dates,decision,*,provider_data_only_verified=False):
        if provider_data_only_verified is not True:raise PilotError('provider_data_scope_not_verified')
        if not all(isinstance(x,str) and re.fullmatch(r'[!-~]{1,256}',x) for x in (key,secret)):
            raise PilotError('invalid_data_credential')
        p=plan(snapshot,published,prior_dates,decision);_,d=_scope(snapshot,published,prior_dates,decision)
        self._key=key;self._secret=secret
        self._requests={r['name']:(r['path'],r['query']) for r in p['iex_quotes']+p['sip_minutes']}
        self._trade_params={i:dict(feed='sip',start=t.isoformat(),end=(t+M).isoformat(),limit=10000)
                            for i,t in enumerate((d-16*M,d-M))}
        self._tokens={};self._lock=threading.Lock();self._used=set();self._active=0;self._blocked=False
        if len(self._requests)!=24:raise ValueError('invalid finite data plan')
    def _begin(self,name):
        with self._lock:
            if self._blocked or name in self._used or len(self._used)>=28 or self._active>=3:
                raise PilotError('data_request_blocked')
            if name in self._requests:
                path,query=self._requests[name]
            else:
                m=re.fullmatch(r'dia_trade_([01])_([01])',name or '')
                if not m:raise PilotError('data_request_not_allowlisted')
                i,j=map(int,m.groups())
                params=dict(self._trade_params[i])
                if j:
                    token=self._tokens.get(i)
                    if not token:raise PilotError('unavailable_page_token')
                    params['page_token']=token
                path,query='/v2/stocks/DIA/trades',urlencode(params)
            self._used.add(name);self._active+=1
            return path,query
    def read(self,name):
        # Never accept caller-supplied URLs, methods, feed or symbol values.
        path,query=self._begin(name);conn=None
        try:
            conn=http.client.HTTPSConnection('data.alpaca.markets',timeout=15,context=ssl.create_default_context())
            conn.request('GET',path+'?'+query,headers={'APCA-API-KEY-ID':self._key,
                         'APCA-API-SECRET-KEY':self._secret,'Accept':'application/json'})
            rsp=conn.getresponse()
            if rsp.status!=200:raise PilotError('data_http_'+str(rsp.status))
            raw=rsp.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise PilotError('data_response_too_large')
            p=json.loads(raw)
            if not isinstance(p,dict):raise PilotError('data_shape')
            m=re.fullmatch(r'dia_trade_([01])_0',name)
            if m:
                tok=p.get('next_page_token')
                if 'next_page_token' not in p or (tok is not None and (
                    not isinstance(tok,str) or not tok or len(tok)>1024)):
                    raise PilotError('invalid_page_token')
                with self._lock:self._tokens[int(m[1])]=tok
            return p
        except PilotError:
            with self._lock:self._blocked=True
            raise
        except Exception:
            with self._lock:self._blocked=True
            raise PilotError('data_transport_or_protocol') from None
        finally:
            with self._lock:self._active-=1
            if conn is not None:
                try:conn.close()
                except Exception:pass
