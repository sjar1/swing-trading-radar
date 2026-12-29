"""Offline whole-history source fallback, never mixed-feed indicators or orders.

Compare immutable IEX control with a stricter candidate: one source must
supply the entire price/volume prefix (session VWAP), with independent IEX
quote freshness at the actual decision. Both current-K-line label hypotheses
remain separate. Later revisions are not decision-time observations.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from bot2_crossfeed_asof import _dt, _index, _at, _window, M, PRICE_TOL, DELAYS, MAX_OBSERVATIONS
from bot2_moomoo_cur_kline_asof import SOURCE
from bot2_data_confidence import prior_quote
from bot2_moomoo_readonly import BENCHMARKS, code

BAD={'invalid_latest_price','conflicting_revision'}
CATEGORIES=('original_joint','alternate_joint_increment','both_sources_disagree',
            'invalid_revision','no_coherent_history','quote_missing_or_invalid')

def _history(idx,source,name,mode,o,n,cut):
    return [_at(idx,source,name,o+i*M,mode,cut) for i in range(n)]

def _complete(rows):
    return len(rows)>=22 and all(p is not None and v is not None for _,p,v in rows)

def _conflict(a,b):
    # Compare overlapping OHLC only, never assume equal cross-provider volume.
    return any(p is not None and q is not None and
        any(abs(x-y)>PRICE_TOL for x,y in zip(p,q,strict=True))
        for (_,p,_),(_,q,_) in zip(a,b,strict=True))

def _quote_index(quotes,names,o,a):
    if not isinstance(quotes,(list,tuple)) or len(quotes)>200000:
        raise ValueError('bounded quotes required')
    result=defaultdict(list)
    for q in quotes:
        if not isinstance(q,dict) or q.get('source')!='iex' or q.get('symbol') not in names:
            raise ValueError('independent IEX quotes only')
        t,r=_dt(q['t']),_dt(q['received_at'])
        if not o<=t<=r<=a:raise ValueError('invalid quote clock')
        result[q['symbol']].append((t,r,q))
    return result

def _quote(idx,name,cut):
    eligible=[(t,r,q) for t,r,q in idx.get(name,()) if r<cut and t<cut]
    if not eligible:return 'unavailable'
    newest=max(t for t,_,_ in eligible)
    vals=[q for t,_,q in eligible if t==newest]
    signature=lambda q:tuple(q.get(k) for k in ('bp','ap','bs','as'))
    if any(signature(q)!=signature(vals[0]) for q in vals):return 'conflicting_latest'
    return prior_quote(vals[0],cut)

def _row(a,b,q):
    base=_complete(a);alt=_complete(b)
    # The control is unchanged. Candidate conflict veto is separately counted.
    veto=any(s in BAD for s,_,_ in a+b)
    disagree=_conflict(a,b)
    if veto:k='invalid_revision'
    elif disagree:k='both_sources_disagree'
    elif not (base or alt):k='no_coherent_history'
    elif q!='fresh':k='quote_missing_or_invalid'
    elif base:k='original_joint'
    else:k='alternate_joint_increment'
    union=all((p is not None and v is not None) or (s is not None and w is not None)
        for (_,p,v),(_,s,w) in zip(a,b,strict=True))
    return dict(category=k,original=base and q=='fresh',alternate=alt and q=='fresh',
        challenger=k in ('original_joint','alternate_joint_increment'),
        union_only=union and not(base or alt),fresh_quote=q=='fresh',
        complete_iex=base,complete_alternate=alt)

def review(records,quotes,roster,cohort,opening,closing,audit_at,decisions):
    """In-memory only, aggregate counts, no prices returned. Caller authenticates
    frozen roster, provider receipt provenance and normalized volume semantics.
    Unverified time-label hypotheses never become selection options.
    """
    names=tuple(roster);quality=tuple(cohort)
    if len(names)!=500 or len(set(names))!=500 or len(quality)!=26 or len(set(quality))!=26 or not set(quality)<=set(names) or set(names)&set(BENCHMARKS):
        raise ValueError('exact original frozen scope required')
    for s in names:code(s)
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(d<o+25*M for d in ds):raise ValueError('full entry history required')
    if (not isinstance(records,(list,tuple)) or len(records)>MAX_OBSERVATIONS or
        any(not isinstance(r,dict) or r.get('source') not in ('iex',SOURCE) for r in records)):
        raise ValueError('no delayed reference or unrelated stream in decision input')
    allnames=names+BENCHMARKS
    # Internal alias only; never accept push from callers.
    rows=[dict(r,source='moomoo_kline') if r['source']==SOURCE else r for r in records]
    idx,_=_index(rows,set(allnames),o,c,a);qi=_quote_index(quotes,set(allnames),o,a)
    groups={'universe':names,'cohort':quality,'benchmarks':BENCHMARKS}
    out=[]
    for d in ds:
        n=int((d-o)/M);entry={'decision':d.isoformat(),'delays':{}}
        for lag in DELAYS:
            cut=d+timedelta(seconds=lag)
            if cut>a or cut>=c:
                entry['delays'][str(lag)]={'status':'unobserved'}
                continue
            base={s:_history(idx,'iex',s,'open',o,n,cut) for s in allnames}
            q={s:_quote(qi,s,cut) for s in allnames}
            modes={}
            for mode in ('open','close'):
                rr={s:_row(base[s],_history(idx,'moomoo_kline',s,mode,o,n,cut),q[s]) for s in allnames}
                book={}
                for label,g in groups.items():
                    z=[rr[s] for s in g];cnt=Counter(v['category'] for v in z)
                    old=sum(v['original'] for v in z);new=sum(v['challenger'] for v in z)
                    added=sum(v['challenger'] and not v['original'] for v in z)
                    lost=sum(v['original'] and not v['challenger'] for v in z)
                    if old+added-lost!=new:raise AssertionError('bad support partition')
                    book[label]=dict(expected=len(g),partition={k:cnt[k] for k in CATEGORIES},
                        original_joint=old,challenger_joint=new,added=added,lost=lost,
                        apparent_mixed_union_only=sum(v['union_only'] for v in z),
                        complete_iex=sum(v['complete_iex'] for v in z),
                        complete_alternate=sum(v['complete_alternate'] for v in z),
                        fresh_quotes=sum(v['fresh_quote'] for v in z))
                modes[mode]=dict(groups=book,all_four_coherent_quote=book['benchmarks']['challenger_joint']==4)
            entry['delays'][str(lag)]=dict(status='shadow_only',cutoff=cut.isoformat(),modes=modes)
        out.append(entry)
    return dict(version='bot2_coherent_input_shadow_v1',entries=out,
        original_control_unchanged=True,prior_volume_compatibility_verified=False,
        peer_gate_verified=False,label_semantics_verified=False,
        volumes_mixed=False,admitted_for_execution=False,orders_submitted=0)
