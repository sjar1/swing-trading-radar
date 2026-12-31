"""Research-only alternative to two fresh quote pairs across all 500 stocks.

Native IEX five-minute price context, lagged one complete five-minute bar.
At decision D compare closes at D-20m and D-5m; both completed and actually
received strictly before D. Not a substitute for fresh target execution
quotes or target minute/technical inputs. No networking or trading.
"""
from collections import Counter, defaultdict
from math import isfinite
from bot2_crossfeed_asof import _dt, _index, _at, M, MAX_OBSERVATIONS
from bot2_coherent_input_shadow import _quote_index, _quote
from bot2_ranked_data_challenger import freeze, digest
from bot2_data_cohort import validate
from bot2_peer_breadth import classify, counts, totals, THRESHOLDS, risk_cell
from bot2_moomoo_readonly import BENCHMARKS

VERSION = 'native_context_rolling50_v1'
SOURCE = 'iex_native_5min'
STEP = 5*M
MIN_PEERS = 375


def native_decisions(snapshot):
    """Same original entry-window grid; no trading-module import."""
    validate(snapshot)
    w=snapshot['window']
    o,end,entry,c=map(_dt,(w['open'],w['entry_end'],w['entry_start'],w['close']))
    if c-o!=390*M or _dt(snapshot['frozen_at'])>=o:
        raise ValueError('regular pre-open frozen session required')
    return tuple(o+i*M for i in range(25,390,5) if entry<=o+i*M<end)


def _shape(rows):
    # Identical original watermark support predicate; never compute signal.
    valid=[p is not None and v is not None for _,p,v in rows]
    n=len(valid)
    return n>=22 and all(valid[-22:]) and sum(valid[:15])>=12 and 5*sum(valid)>=4*n


def _price(row):
    p = tuple(row.get(k) for k in ('o','h','l','c'))
    if not all(type(x) in (int,float) and isfinite(x) and x>0 for x in p):
        return None
    if not p[2]<=min(p[0],p[3])<=max(p[0],p[3])<=p[1]:
        return None
    # Direction-only context: do not use native volume as target minute volume.
    return p


def _native_index(records,names,o,c,a):
    if not isinstance(records,(list,tuple)) or len(records)>504*78*6:
        raise ValueError('bounded native observations required')
    idx=defaultdict(list)
    for r in records:
        if not isinstance(r,dict) or r.get('source')!=SOURCE or r.get('symbol') not in names:
            raise ValueError('foreign native receipt')
        label,rev,rec=map(_dt,(r['label'],r['revision_at'],r['received_at']))
        if not o<=label<c or (label-o)%STEP or not label<=rev<=rec<=a:
            raise ValueError('invalid native receipt lineage')
        idx[r['symbol'],label].append((rev,rec,_price(r)))
    return idx


def _native_at(idx,s,label,d):
    rows=idx.get((s,label),())
    known=[(rev,p) for rev,rec,p in rows if rec<d]
    if not known:
        return ('late' if rows else 'missing'),None
    rev=max(t for t,_ in known)
    values={p for t,p in known if t==rev}
    if len(values)!=1:return 'conflicting_revision',None
    if rev<label+STEP:return 'incomplete_revision',None
    p=next(iter(values))
    return ('invalid_price',None) if p is None else ('known',p[3])


def _direction(x,y):
    return None if x is None or y is None else int(y>x)-int(y<x)


def _reference_index(records,names,o,c,a,d):
    # Mature independent SIP reference is evaluation only. Reject early
    # receipts from this lane; never admit it to selection or live gates.
    if not isinstance(records,(list,tuple)) or len(records)>MAX_OBSERVATIONS or any(
            not isinstance(r,dict) or r.get('source')!='sip' or r.get('symbol') not in names for r in records):
        raise ValueError('independent SIP reference only')
    eligible=[r for r in records if d+15*M<=_dt(r['received_at'])<a]
    return _index(eligible,names,o,c,a)[0]


def _context(p,o,c,d,a,cut,native_receipts):
    roster=p['ranked']; names=set(roster)|set(BENCHMARKS)
    idx=_native_index(native_receipts,names,o,c,a)
    first,last=d-25*M,d-10*M
    signs={};returns={};status=Counter()
    for s in names:
        f,x=_native_at(idx,s,first,cut); l,y=_native_at(idx,s,last,cut)
        signs[s]=_direction(x,y)
        if signs[s] is not None:
            change=y/x-1
            if isfinite(change):returns[s]=change
        if s in roster:status.update((f,l))
    # Rank only prior-qualified stock names, using data actually known.
    # No forced refill: positive own move AND outperformance vs SPY.
    prior_order={s:i for i,s in enumerate(p['eligible'])}
    rankable=[s for s in p['eligible'] if s in returns and 'SPY' in returns
              and signs[s]==1 and returns[s]>returns['SPY']]
    rankable.sort(key=lambda s:(-(returns[s]-returns['SPY']),prior_order[s],s))
    selected=tuple(rankable[:50])
    return signs,returns,status,rankable,selected,first,last


def select_targets(snapshot,published,prior_dates,decision,asof,native_receipts):
    """Private in-memory predecision selection for bounded target requests.
    No future receipt is allowed; final review must verify the same digest.
    """
    p=freeze(snapshot,published,prior_dates)
    o,c,d,a=map(_dt,(p['opening'],p['closing'],decision,asof))
    if d not in native_decisions(snapshot) or not d-5*M<a<d:
        raise ValueError('invalid selection cutoff')
    return _context(p,o,c,d,a,a,native_receipts)[4]


def review(snapshot,published,prior_dates,decision,audit_at,native_receipts,
           *,minute_receipts=None,quotes=None,mature_reference=None):
    p=freeze(snapshot,published,prior_dates)
    o,c,d,a=map(_dt,(p['opening'],p['closing'],decision,audit_at))
    decisions=native_decisions(snapshot)
    if d not in decisions or not d<=a<=c+24*60*M:
        raise ValueError('invalid decision or audit')
    roster=p['ranked']; names=set(roster)|set(BENCHMARKS)
    signs,returns,status,rankable,selected,first,last=_context(p,o,c,d,a,d,native_receipts)
    groups={'rolling50':selected,'prior50':p['eligible'][:50],'original26':p['original_cohort']}
    all_benchmark_context=all(signs[s] is not None for s in BENCHMARKS)
    total=totals(roster,signs)
    mi=None
    if minute_receipts is not None:
        if not isinstance(minute_receipts,(list,tuple)) or len(minute_receipts)>MAX_OBSERVATIONS or any(
                not isinstance(r,dict) or r.get('source')!='iex' for r in minute_receipts):
            raise ValueError('IEX target minutes only')
        mi,_=_index(minute_receipts,names,o,c,a)
    qi=None if quotes is None else _quote_index(quotes,names,o,a)
    ref=None
    if mature_reference is not None:
        ri=_reference_index(mature_reference,names,o,c,a,d)
        ref={}
        for s in names:
            x=_at(ri,'sip',s,d-21*M,'open',a)[1]
            y=_at(ri,'sip',s,d-6*M,'open',a)[1]
            ref[s]=_direction(x[3] if x else None,y[3] if y else None)
        rt=totals(roster,ref)
    out={}
    for key,g in groups.items():
        gate=Counter(); thresholds={str(k):Counter({'pass':0,'fail':0,'unknown':0,'joint_context_pass':0}) for k in THRESHOLDS}
        for s in g:
            n,obs,adv=counts(roster,signs,s,total)
            coverage=obs>=MIN_PEERS
            shape=None if mi is None else _shape([
                _at(mi,'iex',s,o+j*M,'open',d)
                for j in range(int((d-M-o)//M))])
            fresh=None if qi is None else _quote(qi,s,d)=='fresh'
            joint=None if shape is None or fresh is None else (
                coverage and all_benchmark_context and signs[s] is not None and shape and fresh)
            gate.update(peer_coverage=coverage,own_direction_known=signs[s] is not None,
                        minute_shape=bool(shape),fresh_target_quote=bool(fresh),joint=bool(joint))
            for k in THRESHOLDS:
                state=classify(n,obs,adv,k) if coverage else 'unknown'
                thresholds[str(k)][state]+=1
                if joint and state=='pass':thresholds[str(k)]['joint_context_pass']+=1
                if ref is not None:
                    rn,ro,ra=counts(roster,ref,s,rt)
                    thresholds[str(k)][risk_cell(classify(rn,ro,ra,k),state)]+=1
        out[key]=dict(size=len(g),peer_coverage=gate['peer_coverage'],
            own_direction_known=gate['own_direction_known'],
            minute_shape=None if mi is None else gate['minute_shape'],
            fresh_target_quote=None if qi is None else gate['fresh_target_quote'],
            joint_input_count=None if mi is None or qi is None else gate['joint'],
            thresholds={k:{**dict(v),'joint_context_pass':None if mi is None or qi is None else v['joint_context_pass']}
                        for k,v in thresholds.items()})
    agreement=None
    if ref is not None:
        agreement=Counter('both_missing' if signs[s] is None and ref[s] is None else
            'live_missing' if signs[s] is None else 'reference_missing' if ref[s] is None else
            'agree' if signs[s]==ref[s] else 'disagree' for s in roster)
    return dict(version=VERSION,decision=d.isoformat(),audit_at=a.isoformat(),
        feature_close_times=[(first+STEP).isoformat(),(last+STEP).isoformat()],
        feature_age_seconds=300,full_universe=500,other_peer_denominator=499,
        observed_direction=total[1],advancing=total[2],endpoint_status=dict(status),
        prior_eligible=len(p['eligible']),rankable=len(rankable),selected_count=len(selected),
        shortfall=50-len(selected),selected_sha256=digest(selected),
        overlap_prior50=len(set(selected)&set(groups['prior50'])),
        overlap_original26=len(set(selected)&set(groups['original26'])),
        benchmark_context={s:signs[s] is not None for s in BENCHMARKS},
        groups=out,reference_agreement=None if agreement is None else dict(agreement),
        quote_and_minute_receipt_required=True,prior_RVOL_verified=False,
        execution_admitted=False,orders_submitted=0)
