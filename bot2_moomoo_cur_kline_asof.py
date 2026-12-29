"""Offline current-K-line adapter and exact cross-feed as-of audit.

Distinct from RT_DATA and KLINE push. Request-start is a conservative
post-close observation lower bound, not exchange publication or finality.
Caller must independently authenticate exact roster and receipt provenance.
No network, persisted prices, mixed-source volumes or trading admission.
"""
from collections import Counter,defaultdict
from datetime import timedelta
from bot2_crossfeed_asof import _dt,_index,_at,_compare,_support,_positive,M,PRICE_TOL
from bot2_moomoo_readonly import code,_ms,NY,_data

SOURCE='moomoo_cur_kline'
MAX_ROWS=370

def current_observations(payload,symbol,opening,closing,requested_at,received_at):
    o,c,s,a=map(_dt,(opening,closing,requested_at,received_at))
    if c-o!=390*M or not o<=s<=a<=c:raise ValueError('invalid regular receipt window')
    d=_data(payload);rows=d.get('kline_list') if d is not None else None
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError('unavailable current-kline response')
    by=defaultdict(list);day=int(o.astimezone(NY).strftime('%Y%m%d'))
    for row in rows:
        if not isinstance(row,dict) or row.get('code')!=code(symbol):raise ValueError('foreign current-kline row')
        t=_ms(row.get('time_key'))
        if t is None or t.second or t.microsecond:raise ValueError('malformed current-kline label')
        if not o<=t<=c or t>a:continue
        by[t].append(row)
    if not by:raise ValueError('no current-session labels')
    newest=max(by)
    # Include explicit invalid records for duplicate/invalid or absent slots
    # inside the bounded returned interval: a later known missing/invalid result
    # cannot silently resurrect an older receipt. Outside that interval no
    # claim of observation; current endpoint has a rolling 370-row cap.
    records=[]
    for j in range(int((newest-min(by))/M)+1):
        t=min(by)+j*M;v=by.get(t,[]);r=v[0] if len(v)==1 and t!=newest else {}
        if r.get('date')!=day:r={}
        vol=r.get('volume')
        # Same criterion as the validated diagnostic, no partial bad-volume
        # record treated as a validated current candlestick.
        values=tuple(r.get(k) for k in ('open_price','high_price','low_price','close_price'))
        if not (type(vol) is int and _positive(vol) and all(map(_positive,values))
                and values[2]<=min(values[0],values[3])<=max(values[0],values[3])<=values[1]):
            values=(None,)*4;vol=None
        records.append(dict(source=SOURCE,symbol=symbol,label=t,revision_at=s,received_at=a,
                            **dict(zip(('o','h','l','c'),values)),v=vol,
                            volume_unit='shares_per_minute' if vol is not None else None))
    return records

def audit(cur,reference,names,opening,closing,decision,audit_at):
    """Exact endpoint alignment at the chosen *later* audit and original decision.
    Mature SIP may be used only as later reference, not as an input at decision.
    Report both label hypotheses; no claim about BBO or source finality.
    """
    o,c,d,a=map(_dt,(opening,closing,decision,audit_at))
    names=tuple(names)
    if not 1<=len(names)<=30 or len(set(names))!=len(names) or c-o!=390*M or not o<d<=c or (d-o)%M or not d<=a<=c+timedelta(days=1):
        raise ValueError('invalid decision or roster')
    if len(cur)>60*391 or len(reference)>120*391 or any(r.get('source')!=SOURCE for r in cur) or any(r.get('source') not in ('iex','sip') for r in reference):
        raise ValueError('invalid sources or bounded receipt')
    # Reuse audited index logic but segregate current K-line from push. The
    # temporary alias never escapes this routine and cannot receive push records.
    internal=[dict(r,source='moomoo_kline') for r in cur]
    idx,_=_index(internal+list(reference),set(names),o,c,a)
    n=int((d-o)/M);out={}
    for mode in ('open','close'):
        result={}
        for name in names:
            later=[_at(idx,'moomoo_kline',name,o+j*M,mode,a) for j in range(n)]
            asof=[_at(idx,'moomoo_kline',name,o+j*M,mode,d) for j in range(n)]
            base=[_at(idx,'iex',name,o+j*M,'open',d) for j in range(n)]
            # Do not accept an SIP reference until 15 minutes after interval end.
            sip=[_at(idx,'sip',name,o+j*M,'open',a) if a>=o+(j+1)*M+15*M else ('not_mature',None,None) for j in range(n)]
            iexlater=[_at(idx,'iex',name,o+j*M,'open',a) for j in range(n)]
            compare=lambda x,y:dict(_compare(x,y,False))
            paired=Counter()
            for x,y in zip(asof,base,strict=True):
                p,q=x[1],y[1]
                if p is None and q is None:paired['both_missing']+=1
                elif p is None:paired['iex_only']+=1
                elif q is None:paired['moomoo_only']+=1
                elif all(abs(u-v)<=PRICE_TOL for u,v in zip(p,q,strict=True)):paired['agree']+=1
                else:paired['conflict']+=1
            result[name]=dict(expected=n,asof_support=_support(asof),later_support=_support(later),
                paired_asof=dict(paired),later_vs_iex=compare(later,iexlater),later_vs_mature_sip=compare(later,sip))
        out[mode]=result
    return dict(source=SOURCE,decision=d.isoformat(),audit_at=a.isoformat(),modes=out,
                final_bar_semantics_verified=False,delayed_sip_live_substitution=False,
                price_series_combined=False,admitted_for_execution=False,orders_submitted=0)
