"""Offline specification and receipt reducer for one bounded two-feed context pilot.

No network, credential access, order, execution admission or volume merging.
All timestamps/roster/response ownership must be independently authenticated by
the isolated runner. Both inputs of each direction belong to one provider.
IEX quote envelopes and Moomoo regular quote prices are NOT minute bars.
"""
from collections import Counter
from datetime import timedelta
from math import isfinite
from urllib.parse import urlencode
from bot2_data_confidence import timestamp,valid
from bot2_moomoo_breadth_context_shadow import _batches,_anchor,M,AGES
from bot2_moomoo_regular_quote_pool import request_spec
from bot2_moomoo_readonly import BENCHMARKS
from bot2_ranked_data_challenger import freeze
from bot2_peer_breadth import separated,totals,counts,classify,risk_cell,CELLS,THRESHOLDS

VERSION='bot2_joint_context_pilot_v1'
LAGS=(0,2,5)
QAGE=5
S=timedelta(seconds=1)

def _positive(v):return type(v) in (int,float) and isfinite(v) and v>0

def _iex_batches(p):
    priority=tuple(p['original_cohort'])+BENCHMARKS
    rest=tuple(s for s in p['ranked'] if s not in priority)
    if len(priority)!=30 or len(rest)!=474:raise ValueError('exact prior roster')
    return tuple(rest[i:i+100] for i in range(0,len(rest),100))+(priority,)

def _scope(snapshot,published,prior_dates,decision):
    p=freeze(snapshot,published,prior_dates)
    d=timestamp(decision);o,c=map(timestamp,(p['opening'],p['closing']))
    if len(p['eligible'])<250 or len(p['original_cohort'])!=26 or not o+25*M<=d<=c-30*M or (d-o)%(5*M):
        raise ValueError('fixed regular session cutoff required')
    return p,d

def plan(snapshot,published,prior_dates,decision):
    """Immutable fixed request plan; no transport calls.

    4 regular quote POSTs, 4 Moomoo GETs (quota before/after and DIA twice),
    12 IEX quote GETs, 12 mature SIP exact-minute bar GETs, <=4 SIP DIA trade
    page GETs. No retries, subscriptions, dynamically enlarged pages or scope.
    """
    p,d=_scope(snapshot,published,prior_dates,decision);q=_iex_batches(p)
    quotes=[];bars=[]
    for k,cut in enumerate((d-15*M,d)):
        for i,names in enumerate(q):
            params=dict(symbols=','.join(names),feed='iex')
            quotes.append(dict(name=f'iex_{k}_{i}',method='GET',path='/v2/stocks/quotes/latest',
                query=urlencode(params),anchor=cut.isoformat(),symbols=len(names),network_calls=0))
            t=cut-M;params.update(feed='sip',timeframe='1Min',start=t.isoformat(),
                           end=(cut-S).isoformat(),limit=200,adjustment='raw')
            bars.append(dict(name=f'sip_{k}_{i}',method='GET',path='/v2/stocks/bars',
                query=urlencode(params),label=t.isoformat(),symbols=len(names),network_calls=0))
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],decision=d.isoformat(),
        prior250=250,original_cohort=26,original_universe=500,required_peers=375,
        moomoo_posts=[dict(name=f'mm_{k}_{i}',anchor=cut.isoformat(),**request_spec(names))
                      for k,cut in enumerate((d-15*M,d)) for i,names in enumerate(_batches(p))],
        iex_quotes=quotes,sip_minutes=bars,moomoo_gets=4,maximum_dia_trade_pages=4,
        maximum_alpaca_gets=28,maximum_moomoo_requests=8,maximum_iex_parallel=3,
        subscription_units=0,network_calls=0,admitted_for_execution=False)

def _receipt(r,names):
    if not isinstance(r,dict) or tuple(r['names'])!=names:raise ValueError('wrong batch membership')
    req,rec=map(timestamp,(r['requested_at'],r['received_at']))
    if rec<req:raise ValueError('reversed receipt')
    return req,rec

def _keyed(receipts,batches):
    if not isinstance(receipts,dict) or any(type(i) is not int or not 0<=i<len(batches) for i in receipts):
        raise ValueError('unbounded or duplicate batch')
    return [(i,r,*_receipt(r,batches[i])) for i,r in sorted(receipts.items())]

def _mm(inputs,p,base,cut):
    batches=_batches(p);rows=_keyed(inputs,batches);eligible=[];previous=None
    # The predeclared serial first/reserve query must not be reordered/reused.
    if rows and [x[0] for x in rows]!=list(range(len(rows))):raise ValueError('incomplete request prefix')
    for i,r,req,rec in rows:
        if not base-25*S<=req<=rec<=base+5*S or previous is not None and req<previous:
            raise ValueError('Moomoo timing outside fixed observation')
        previous=rec
        if rec<cut:eligible.append(r)
    return _anchor(eligible,p,cut)[0]

def _parallel(rows):
    # At a tie, ending work frees a slot before new work; instantaneous
    # receipts are counted as one request, but occupy no positive interval.
    events=sorted([(t,k) for _,_,a,b in rows if a<b for t,k in ((a,1),(b,-1))])
    n=maximum=0
    for _,k in events:
        n+=k;maximum=max(maximum,n)
    return max(maximum,int(bool(rows)))

def _iex(inputs,p,base,cut):
    batches=_iex_batches(p);rows=_keyed(inputs,batches)
    if _parallel(rows)>3:raise ValueError('parallel budget exceeded')
    # Keep the priority batch last, even in the synchronized design. No
    # missing earlier batches may be silently counted as contemporaneous.
    prior=[x for x in rows if x[0]<5];last=[x for x in rows if x[0]==5]
    if last and (len(prior)!=5 or last[0][2]<max(x[3] for x in prior)):
        raise ValueError('priority receipt out of sequence')
    result={};reasons=Counter()
    for i,r,req,rec in rows:
        if not base-25*S<=req<=rec<=base+5*S:
            raise ValueError('IEX timing outside fixed observation')
        if rec>=cut:
            reasons['late_receipt']+=len(batches[i]);continue
        if r.get('feed')!='iex':raise ValueError('wrong quote feed')
        payload=r.get('payload');quotes=payload.get('quotes') if isinstance(payload,dict) else None
        if not isinstance(quotes,dict) or set(quotes)-set(batches[i]):raise ValueError('foreign quote')
        for name in batches[i]:
            quote=quotes.get(name)
            if not isinstance(quote,dict):
                reasons['missing_quote']+=1;continue
            try:t=timestamp(quote['t'])
            except (ValueError,KeyError,TypeError):reasons['invalid_timestamp']+=1;continue
            if not timestamp(p['opening'])<=t<=rec or t>=cut:
                reasons['invalid_timestamp']+=1;continue
            if not all(_positive(quote.get(k)) for k in ('bp','ap','bs','as')) or not quote['bp']<quote['ap']:
                reasons['invalid_quote']+=1;continue
            bid,ask=quote['bp'],quote['ap'];age=(cut-t).total_seconds()
            result[name]=(age,(bid,ask) if ask/bid<=1.002 else None)
            reasons['narrow_quote' if ask/bid<=1.002 else 'wide_quote']+=1
    reasons['unrequested']=sum(len(batches[i]) for i in range(6) if i not in inputs)
    if sum(reasons.values())!=504:raise ValueError('quote status partition')
    return result,dict(reasons)

def _sip(inputs,p,d,audit):
    """Derive exact mature SIP direction only from bounded raw receipt pairs.
    Missing bars are absent; pages without verified completion are rejected.
    """
    batches=_iex_batches(p);names=tuple(p['ranked'])+BENCHMARKS;values=[]
    for k,cut in enumerate((d-15*M,d)):
        allbars={};rows=_keyed(inputs[k],batches);label=cut-M
        for i,r,req,rec in rows:
            if r.get('feed')!='sip' or timestamp(r['label'])!=label or not d+20*M<=req<=rec<=audit:
                raise ValueError('immature or unmatched SIP reference')
            x=r.get('payload')
            if not isinstance(x,dict) or 'next_page_token' not in x or x['next_page_token'] not in (None,''):
                raise ValueError('incomplete SIP page')
            b=x.get('bars')
            if not isinstance(b,dict) or set(b)-set(batches[i]):raise ValueError('foreign SIP bar')
            for s,v in b.items():
                if not isinstance(v,list) or len(v)>1:raise ValueError('ambiguous SIP minute')
                if not v:continue
                row=v[0]
                if not isinstance(row,dict) or timestamp(row['t'])!=label:raise ValueError('SIP timestamp mismatch')
                if valid(row):allbars[s]=row['c']
        values.append(allbars)
    x,y=values
    return {s:(y[s]>x[s])-(y[s]<x[s]) if s in x and s in y else None for s in names}

def _risk(roster,targets,signs,ref):
    total,rt=totals(roster,signs),totals(roster,ref)
    risk={str(k):Counter({v:0 for v in CELLS}) for k in THRESHOLDS};gates=0
    for s in targets:
        n,o,u=counts(roster,signs,s,total);_,ro,ru=counts(roster,ref,s,rt)
        gates+=o>=375
        for k in THRESHOLDS:
            state=classify(n,o,u,k) if o>=375 else 'unknown'
            risk[str(k)][risk_cell(classify(n,ro,ru,k),state)]+=1
    return dict(target_coverage_pass=gates,reference_risk={k:dict(v) for k,v in risk.items()})

def _group(roster,targets,l,r,il,ir,refs,age,bench=False):
    n=len(targets);allnames=tuple(roster)+BENCHMARKS;mm={};iex={};joint={};states={}
    for s in allnames:
        a,b=l.get(s),r.get(s);x,y=il.get(s),ir.get(s)
        mm[s]=(b[1]>a[1])-(b[1]<a[1]) if a and b and a[0]<=age and b[0]<=age else None
        iex[s]=separated(x[1],y[1]) if x and y and x[0]<=age and y[0]<=age else None
        i,j=iex[s],mm[s]
        if i is None and j is None:state='both_missing';v=None
        elif i is None:state='moomoo_only';v=j
        elif j is None:state='iex_only';v=i
        elif i==j:state='agree';v=i
        else:state='conflict';v=None
        states[s]=state;joint[s]=v
    source=Counter(states[s] for s in targets)
    incremental_refs=Counter('reference_unknown' if refs[s] is None else 'agree' if joint[s]==refs[s] else 'disagree'
                             for s in targets if states[s]=='moomoo_only')
    modes={}
    for label,signs in (('iex_quote_envelope',iex),('moomoo_regular_price',mm),('conflict_veto_union',joint)):
        observed=sum(signs[s] is not None for s in targets)
        ref_partition=Counter('both_missing' if signs[s] is None and refs[s] is None else
            'context_missing' if signs[s] is None else 'reference_missing' if refs[s] is None else
            'agree' if signs[s]==refs[s] else 'disagree' for s in targets)
        modes[label]=dict(paired=observed,reference_partition=dict(ref_partition))
        if not bench:modes[label].update(_risk(roster,targets,signs,refs))
    # Source-only pair counts, exact union, conflict losses; never combine
    # one provider's first anchor with the other's last anchor.
    return dict(expected=n,iex_first_fresh=sum(s in il and il[s][0]<=age for s in targets),
        iex_last_fresh=sum(s in ir and ir[s][0]<=age for s in targets),
        moomoo_first_fresh=sum(s in l and l[s][0]<=age for s in targets),
        moomoo_last_fresh=sum(s in r and r[s][0]<=age for s in targets),
        pair_partition={k:source[k] for k in ('both_missing','moomoo_only','iex_only','agree','conflict')},
        additions=source['moomoo_only'],conflict_losses=source['conflict'],
        net_pairs=source['moomoo_only']-source['conflict'],added_reference=dict(incremental_refs),modes=modes)

def review(snapshot,published,prior_dates,decision,audit_at,moomoo,iex,sip):
    """Offline data-only receipt score. Each input holds (first,last) batch
    dictionaries indexed by fixed ordinal. No raw prices returned.
    """
    p,d=_scope(snapshot,published,prior_dates,decision);audit=timestamp(audit_at)
    if not d+20*M<=audit<timestamp(p['closing'])+M or any(not isinstance(x,(tuple,list)) or len(x)!=2 for x in (moomoo,iex,sip)):
        raise ValueError('unmatched audit or receipt shape')
    ref=_sip(sip,p,d,audit);roster=tuple(p['ranked'])
    groups=dict(universe=roster,prior250=tuple(p['eligible'][:250]),quality_cohort=tuple(p['original_cohort']),benchmarks=BENCHMARKS)
    output={}
    for lag in LAGS:
        base1=d-15*M;base2=d;c1=base1+lag*S;c2=base2+lag*S
        l=_mm(moomoo[0],p,base1,c1);r=_mm(moomoo[1],p,base2,c2)
        il,ilr=_iex(iex[0],p,base1,c1);ir,irr=_iex(iex[1],p,base2,c2)
        output[str(lag)]=dict(iex_first_status=ilr,iex_last_status=irr,ages={str(age):{
            k:_group(roster,v,l,r,il,ir,ref,age,k=='benchmarks') for k,v in groups.items()
            } for age in AGES})
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],decision=d.isoformat(),
        fixed_primary_lag=0,fixed_primary_age=5,observations=output,
        reference_pairs=sum(v is not None for v in ref.values()),reference_expected=len(ref),
        historical_raw_retained=False,source_volume_combined=False,national_bbo_verified=False,
        minute_bar_recovery_claimed=False,admitted_for_execution=False,network_calls=0,orders_submitted=0)
