"""Offline DIA mature SIP trade-condition attribution, never a live bar builder.

Source: Alpaca Market Data FAQ, "How are bars aggregated?".
Use only complete, bounded, explicitly mature SIP trade pages and actual
published comparison bars. Test documented minute rules vs a fixed permissive
all-reported-trades counterfactual. No inference about Moomoo's venue scope or
algorithm, no raw trade/prices emitted, volume not mixed, no orders.
"""
from collections import Counter
from datetime import timedelta,datetime
from math import isfinite
import re
from bot2_data_confidence import timestamp
from bot2_moomoo_freshness_pilot import PRICE_TOL
from bot2_moomoo_readonly import NY

M=timedelta(minutes=1)
# These are single-character machine-readable rule codes, not copied prose.
PRICE={'A':set(' EFKLOTX56'),'B':set(' EFKLOTX56'),'C':set('@ABDFKLOTXY56')}
VOL_ONLY={'A':set('BCHINPRUVZ47'),'B':set('BCHINPRUVZ47'),'C':set('CGHINPRUVWZ47')}
NO_UPDATE=set('MQ9')
MAX_PAGES=2
MAX_TRADES=10000

def flags(tape,conditions):
    """Minute rules only. Unknown or wrong-tape code must abstain."""
    if tape not in PRICE or not isinstance(conditions,list) or not conditions or len(conditions)>12:
        return None
    if any(type(c) is not str or len(c)!=1 or c not in PRICE[tape]|VOL_ONLY[tape]|NO_UPDATE for c in conditions):
        return None
    return (all(c in PRICE[tape] for c in conditions),not any(c in NO_UPDATE for c in conditions))

def _ns(value):
    if not isinstance(value,str):raise ValueError('RFC3339 trade timestamp required')
    m=re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?(Z|[+-]\d{2}:\d{2})',value)
    if not m:raise ValueError('invalid trade timestamp')
    t=datetime.fromisoformat(m[1]+m[3].replace('Z','+00:00'))
    return int(t.timestamp())*10**9+int((m[2] or '').ljust(9,'0'))

def _bar_ns(t):return int(t.timestamp())*10**9

def _valid_value(v):
    return type(v) in (int,float) and isfinite(v) and v>0

def _valid_bar(p):
    return isinstance(p,(tuple,list)) and len(p)==5 and all(_valid_value(x) for x in p) and type(p[4]) is int and p[2]<=min(p[0],p[3])<=max(p[0],p[3])<=p[1]

def _compare(a,b):
    if a is None and b is None:return 'both_missing'
    if a is None:return 'reconstruction_missing'
    if b is None:return 'reference_missing'
    return 'ohlcv_agree' if all(abs(x-y)<=PRICE_TOL for x,y in zip(a[:4],b[:4],strict=True)) and a[4]==b[4] else (
        'ohlc_only_agree' if all(abs(x-y)<=PRICE_TOL for x,y in zip(a[:4],b[:4],strict=True)) else 'ohlc_differs')

def _assemble(rows,permissive=False):
    prices=[];volume=0
    for t,p,size,rule in rows:
        if rule is None and not permissive:return None,'unknown_conditions'
        use_p,use_v=(True,True) if permissive else rule
        if use_p:prices.append((t,p))
        if use_v:volume+=size
    if not prices or not volume:return None,'no_eligible_bar'
    # Ambiguous equal-nanosecond endpoint ordering cannot determine O/C.
    first,final=prices[0][0],prices[-1][0]
    if (len({p for t,p in prices if t==first})>1 or len({p for t,p in prices if t==final})>1):
        return None,'ambiguous_endpoint_order'
    p=[x[1] for x in prices]
    return (p[0],max(p),min(p),p[-1],volume),'complete_diagnostic'

def _parse(receipt,begin,audit):
    end=begin+M
    if receipt is None:return None,{'status':'unobserved','pages':0}
    if (receipt.get('symbol')!='DIA' or receipt.get('feed')!='sip' or
        timestamp(receipt['start'])!=begin or timestamp(receipt['end'])!=end):
        raise ValueError('wrong DIA trade scope')
    req,rec=map(timestamp,(receipt['requested_at'],receipt['received_at']))
    if not end+20*M<=req<=rec<=audit:raise ValueError('immature or future trade reference')
    pages=receipt.get('pages')
    if not isinstance(pages,list) or not 1<=len(pages)<=MAX_PAGES:raise ValueError('unbounded trade pages')
    current=None;tokens=set();seen=set();prev=None;rows=[];classes=Counter();venues=Counter();excluded_endpoint=0
    low,high=_bar_ns(begin),_bar_ns(end)
    for page in pages:
        if page.get('request_page_token')!=current:raise ValueError('nonconsecutive trade pages')
        body=page.get('payload')
        if not isinstance(body,dict) or body.get('symbol')!='DIA' or 'next_page_token' not in body:
            raise ValueError('unverified trade page')
        trades=body.get('trades')
        if not isinstance(trades,list) or len(trades)>MAX_TRADES:raise ValueError('unbounded trade rows')
        for r in trades:
            t=_ns(r['t']);p=r.get('p');size=r.get('s');x=r.get('x');i=r.get('i')
            if (not low<=t<=high or prev is not None and t<prev or not _valid_value(p) or
                type(size) is not int or size<=0 or type(x) is not str or len(x)!=1 or
                type(i) is not int or i<0):
                raise ValueError('invalid trade chronology or value')
            ident=(x,i)
            if ident in seen:raise ValueError('duplicate trade identity')
            seen.add(ident);prev=t
            if t==high:excluded_endpoint+=1;continue
            f=flags(r.get('z'),r.get('c'));rows.append((t,p,size,f));venues[x]+=1
            classes['unknown' if f is None else 'price_and_volume' if f==(True,True) else
                'volume_only' if f==(False,True) else 'no_update']+=1
        current=body['next_page_token']
        if current is not None:
            if not isinstance(current,str) or not current or current in tokens:raise ValueError('ambiguous pagination')
            tokens.add(current)
        elif page is not pages[-1]:raise ValueError('unexpected page after completion')
    if current is not None:
        return None,{'status':'truncated','pages':len(pages),'observed_rows':len(rows)}
    return rows,dict(status='complete',pages=len(pages),observed_rows=len(rows),conditions=dict(classes),
        exchange_count=len(venues),excluded_next_minute_trades=excluded_endpoint)

def review(decision,audit_at,trade_receipts,sip_bars,moomoo_first):
    """Two predeclared anchors only: D-16m and D-1m, no selection by results.

    sip_bars = exact open-label mature reference map. moomoo_first =
    (requested_at,received_at,label map), independently authenticated.
    This audit never returns a reconstructed bar or replaces provider data.
    """
    d,a=map(timestamp,(decision,audit_at))
    local=d.astimezone(NY)
    if local.second or local.microsecond or local.minute%5 or not (
        (local.hour,local.minute)>=(9,55) and (local.hour,local.minute)<=(15,40)) or a<d+20*M:
        raise ValueError('matched regular decision required')
    starts=(d-16*M,d-M)
    if set(trade_receipts)-set(starts) or set(sip_bars)-set(starts):raise ValueError('unexpected endpoint')
    req,rec,mm=moomoo_first;req,rec=map(timestamp,(req,rec))
    if not d<=req<=rec<d+M or not isinstance(mm,dict) or len(mm)>370:
        raise ValueError('invalid first candidate receipt')
    if any(timestamp(t)>rec or timestamp(t).second or timestamp(t).microsecond for t in mm):
        raise ValueError('invalid Moomoo label')
    output={}
    for t in starts:
        rows,meta=_parse(trade_receipts.get(t),t,a)
        ref=sip_bars.get(t)
        if ref is not None and not _valid_bar(ref):raise ValueError('invalid published SIP comparison')
        item=dict(trade_census=meta)
        if rows is None:item['status']='unavailable';output[t.isoformat()]=item;continue
        official,status=_assemble(rows);permissive,pstatus=_assemble(rows,True)
        control=_compare(official,ref)
        # Conditional attribution: only after documented reconstruction
        # reconciles to the actual published full-SIP reference.
        verified=control=='ohlcv_agree'
        item.update(status='diagnostic_only',documented_rule_state=status,permissive_rule_state=pstatus,
                    documented_vs_published_sip=control,
                    counterfactual_vs_published_sip=_compare(permissive,ref),
                    exact_reference_reconstruction=verified,modes={})
        for label,shift in [('open_label',0),('close_label',1)]:
            value=mm.get(t+shift*M)
            value=value if _valid_bar(value) else None
            item['modes'][label]=dict(moomoo_vs_sip=_compare(value,ref),
                moomoo_vs_documented=_compare(value,official) if verified else 'unverified_reference',
                moomoo_vs_permissive=_compare(value,permissive) if verified else 'unverified_reference',
                permissive_rule_price_explanation_candidate=bool(verified and value is not None and
                    _compare(value,ref)=='ohlc_differs' and _compare(value,permissive) in ('ohlcv_agree','ohlc_only_agree')))
        output[t.isoformat()]=item
    return dict(version='bot2_dia_sip_attribution_v1',decision=d.isoformat(),endpoints=output,
        price_scope_verified=False,actual_moomoo_method_verified=False,raw_values_retained=False,
        delayed_sip_live_substitution=False,admitted_for_execution=False,orders_submitted=0)
