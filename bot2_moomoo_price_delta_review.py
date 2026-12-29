"""Offline aggregate OHLC discrepancy decomposition for the matched-time pilot.

No threshold is a trading waiver. Preserve exact $0.0001 reference match and
both label hypotheses; additional cents are descriptive, unrelated to cost
stress. No raw values or per-symbol price deltas escape. Future actual
observations require separately authorized transient capture.
"""
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from math import isfinite
from bot2_crossfeed_asof import _dt,M
from bot2_moomoo_freshness_pilot import ROSTER,COHORT,BENCHMARKS,PRICE_TOL

BANDS=(Decimal('0.0001'),Decimal('0.005'),Decimal('0.01'),Decimal('0.02'),Decimal('0.05'))
FIELDS=('open','high','low','close')

def _valid(p):
    return (isinstance(p,(tuple,list)) and len(p)==5 and
        all(type(v) in (int,float) and isfinite(v) and v>0 for v in p)
        and p[2]<=min(p[0],p[3])<=max(p[0],p[3])<=p[1]
        and type(p[4]) is int)

def _d(x,y):return abs(Decimal(str(x))-Decimal(str(y)))

def _empty():
    return dict(expected=0,matched=0,missing_candidate=0,missing_reference=0,both_missing=0,
        exact_original=0,all_fields_within=Counter({str(b):0 for b in BANDS}),
        fields_within={k:Counter({str(b):0 for b in BANDS}) for k in FIELDS},
        single_field_difference=Counter({k:0 for k in FIELDS}),
        close_equal_high_low_differ=0,ohlc_disagreement=0)

def _pair(book,x,y):
    book['expected']+=1;x=x if _valid(x) else None;y=y if _valid(y) else None
    if x is None and y is None:book['both_missing']+=1;return
    if x is None:book['missing_candidate']+=1;return
    if y is None:book['missing_reference']+=1;return
    book['matched']+=1
    # Match original float comparator exactly; decimal bands characterize size.
    flags=[abs(a-b)>PRICE_TOL for a,b in zip(x[:4],y[:4],strict=True)]
    exact=not any(flags)
    book['exact_original']+=int(exact);book['ohlc_disagreement']+=int(not exact)
    if sum(flags)==1:book['single_field_difference'][FIELDS[flags.index(True)]]+=1
    book['close_equal_high_low_differ']+=int(not flags[3] and (flags[1] or flags[2]))
    ds=[_d(a,b) for a,b in zip(x[:4],y[:4],strict=True)]
    for b in BANDS:
        book['all_fields_within'][str(b)]+=int(max(ds)<=b)
        for k,d in zip(FIELDS,ds,strict=True):
            book['fields_within'][k][str(b)]+=int(d<=b)

def _direction(a,b):
    if not _valid(a) or not _valid(b):return None
    return (b[3]>a[3])-(b[3]<a[3])

def review(cut,first,reference,reference_requested,reference_received,audit_at):
    """first = normalized per-symbol (request, receipt, minute-label map).
    reference = normalized mature SIP open-label maps. Audit only the original
    22-minute window; each label hypothesis is scored independently. Exact
    timing/source/scope must be authenticated by the caller, no data retrieval.
    """
    cut,rs,rr,at=map(_dt,(cut,reference_requested,reference_received,audit_at))
    if (cut.second or cut.microsecond or cut.minute%5 or not cut+16*M<=rs<=rr<=at
        or set(first)-set(ROSTER) or set(reference)-set(ROSTER)):
        raise ValueError('invalid mature reference or roster')
    starts=[cut-i*M for i in range(22,0,-1)]
    clean={}
    for s,item in first.items():
        req,rec,rows=item;req,rec=map(_dt,(req,rec))
        if not cut<=req<=rec<rs or not isinstance(rows,dict) or len(rows)>370:
            raise ValueError('invalid first receipt')
        normalized={}
        for t,p in rows.items():
            k=_dt(t)
            if k.second or k.microsecond or k>rec or k in normalized:raise ValueError('invalid candidate label')
            normalized[k]=p
        clean[s]=normalized
    refs={}
    for s,rows in reference.items():
        if not isinstance(rows,dict) or len(rows)>22:raise ValueError('invalid reference rows')
        norm={}
        for t,p in rows.items():
            k=_dt(t)
            if k not in starts or k in norm:raise ValueError('invalid reference label')
            norm[k]=p
        refs[s]=norm
    out={}
    groups={'all':ROSTER,'benchmarks':BENCHMARKS,'cohort':COHORT,'DIA':('DIA',)}
    for mode,shift in [('open_label',0),('close_label',1)]:
        result={}
        for g,names in groups.items():
            h=_empty();last=_empty();directions=Counter({k:0 for k in ('agree','disagree','candidate_missing','reference_missing','both_missing')})
            for s in names:
                mm=clean.get(s,{});ref=refs.get(s,{})
                for t in starts:_pair(h,mm.get(t+shift*M),ref.get(t))
                _pair(last,mm.get(starts[-1]+shift*M),ref.get(starts[-1]))
                a=_direction(mm.get(starts[-16]+shift*M),mm.get(starts[-1]+shift*M))
                b=_direction(ref.get(starts[-16]),ref.get(starts[-1]))
                k=('both_missing' if a is None and b is None else 'candidate_missing' if a is None else
                    'reference_missing' if b is None else 'agree' if a==b else 'disagree')
                directions[k]+=1
            result[g]=dict(history22=h,target=last,direction_15m=dict(directions))
        out[mode]=result
    return dict(version='bot2_moomoo_price_delta_v1',decision=cut.isoformat(),modes=out,
        strict_original_price_tolerance=PRICE_TOL,descriptive_bands_dollars=[str(b) for b in BANDS],
        label_semantics_verified=False,raw_values_retained=False,volumes_compared=False,
        delayed_reference_live_substitution=False,admitted_for_execution=False,orders_submitted=0)
