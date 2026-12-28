"""Peer breadth identification and proxy agreement: aggregate research only.

The population is the frozen research universe, not the entire stock market.
Each target is excluded from its own peer denominator. Missing observations
are not presumed flat, random, or advancing. Native bars have different
endpoint semantics; delayed SIP is not a live feed. No trading or networking.
"""
from collections import Counter
from math import ceil
import bot2_data_confidence as c
import bot2_data_cohort as cohort

THRESHOLDS=(50,60,65)
STATES=('pass','fail','unknown')
PROXIES=('iex_minute','iex_cohort','iex_native','iex_native_cohort')
METHODS=('bounds','observed')
CELLS=tuple('ref_'+r+'_proxy_'+p for r in STATES for p in STATES)
EVENTS={
    'any_proxy_pass':tuple(k for k in CELLS if k.endswith('_proxy_pass')),
    'any_false_pass':('ref_fail_proxy_pass',),
    'any_false_fail':('ref_pass_proxy_fail',),
    'any_unresolved_pass':('ref_unknown_proxy_pass',),
    'any_confirmed_pass':('ref_pass_proxy_pass',),
}



def directions(snapshot,minute,native,through):
    cohort.validate(snapshot)
    w=snapshot['window']
    start,end,close,entry=map(c.timestamp,(w['open'],w['entry_end'],w['close'],w['entry_start']))
    through=c.timestamp(through)
    names=sorted(snapshot['volumes']); expected=set(names)|set(c.PROXIES)
    if set(minute)!=expected or set(native)!=expected or not start<=through<close or (through-start)%c.M:
        raise ValueError('Mismatched population or cutoff')
    for rows,step in ((minute,c.M),(native,5*c.M)):
        if any(t<start or t+step-c.M>through or (t-start)%step for v in rows.values() for t in v):
            raise ValueError('Outside matched completed window')
    result={}
    decision=start+25*c.M
    while decision<end and decision-c.M<=through:
        if decision>=entry:
            pairs={}
            for label,rows,first,last in (
                ('minute',minute,decision-16*c.M,decision-c.M),
                ('native',native,decision-20*c.M,decision-5*c.M)):
                pairs[label]={s:c._direction(rows[s].get(first),rows[s].get(last)) for s in names}
            result[decision.isoformat()]=pairs
        decision+=5*c.M
    return result


def classify(n,observed,advancing,threshold):
    """Sharp full-population threshold bounds, with exact integer arithmetic."""
    if not 0<=advancing<=observed<=n or n<=0 or threshold not in THRESHOLDS:
        raise ValueError('Invalid breadth counts')
    if 100*advancing>=threshold*n:return 'pass'
    if 100*(advancing+n-observed)<threshold*n:return 'fail'
    return 'unknown'


def totals(roster,signs):
    return len(roster),sum(signs[s] is not None for s in roster),sum(signs[s]==1 for s in roster)


def counts(roster,signs,target,total):
    n,observed,advancing=total
    n-=int(target in roster)
    if target in roster:
        observed-=int(signs[target] is not None)
        advancing-=int(signs[target]==1)
    return n,observed,advancing


def aggregate(snapshot,rows):
    names=set(snapshot['volumes']); selected=set(cohort.rank(snapshot))
    groups={'universe':names,'quality_cohort':selected}
    out={}
    for label,targets in groups.items():
        stats=Counter(); threshold={str(k):Counter() for k in THRESHOLDS}
        for pairs in rows.values():
            if any(set(v)!=names for v in pairs.values()):raise ValueError('Foreign direction map')
            mt=totals(names,pairs['minute']);nt=totals(names,pairs['native']);qt=totals(selected,pairs['minute'])
            for s in targets:
                n,o,a=counts(names,pairs['minute'],s,mt)
                nn,no,na=counts(names,pairs['native'],s,nt)
                qn,qo,qa=counts(selected,pairs['minute'],s,qt)
                gate=o>=max(5,ceil(.75*n))
                stats.update(slots=1,strict_peer_gate_pass=int(gate),minute_peer_pairs=o,
                             native_peer_pairs=no,expected_peer_pairs=n,
                             native_peer_gate_pass=int(no>=max(5,ceil(.75*nn))),
                             native_gate_only=int(not gate and no>=max(5,ceil(.75*nn))))
                for k in THRESHOLDS:
                    t=threshold[str(k)]
                    m=classify(n,o,a,k); v=classify(nn,no,na,k)
                    q=classify(qn,qo,qa,k) if qn else 'unknown'
                    t['minute_'+m]+=1
                    t['native_'+v]+=1
                    t['cohort_'+q]+=1
                    t['identified_despite_failed_peer_gate']+=int(m!='unknown' and not gate)
                    if m!='unknown' and v!='unknown':
                        t['native_vs_minute_'+('agree' if m==v else 'disagree')]+=1
                    if m!='unknown' and q!='unknown':
                        t['cohort_vs_universe_'+('agree' if m==q else 'disagree')]+=1
        out[label]={'symbols':len(targets),**dict(stats),'thresholds':{k:dict(v) for k,v in threshold.items()}}
    return {'entry_boundaries':len(rows),'groups':out,
            'interpretation':'Diagnostic only; exact missing-peer bounds, native proxy not minute prices; cohort not representative by assumption'}


def risk_cell(ref,proxy):
    if ref not in STATES or proxy not in STATES:raise ValueError('Invalid breadth state')
    return 'ref_'+ref+'_proxy_'+proxy


def risk_update(ongoing,window):
    """One time boundary, irrespective of the number of correlated targets."""
    ongoing['cells'].update(window)
    for event,keys in EVENTS.items():
        ongoing['boundaries'][event]+=int(any(window[k] for k in keys))
    ongoing['boundaries']['with_targets']+=int(bool(sum(window.values())))


def risk_report(r):
    return {'cells':{k:r['cells'][k] for k in CELLS},
            'boundaries':{k:r['boundaries'][k] for k in (*EVENTS,'with_targets')}}


def matched(snapshot,iex,sip,sole_peer=None):
    if set(iex)!=set(sip):raise ValueError('Decision windows differ')
    names=set(snapshot['volumes']); selected=set(cohort.rank(snapshot))
    if sole_peer is not None and (set(sole_peer)!=set(iex) or any(not set(v)<=names for v in sole_peer.values())):
        raise ValueError('Mismatched sole-peer windows or roster')
    result={}
    for label,targets in (('universe',names),('quality_cohort',selected)):
        signs=Counter(); native_signs=Counter(); limits={str(k):Counter() for k in THRESHOLDS}
        risks={str(k):{p+'_'+m:dict(cells=Counter(),boundaries=Counter()) for p in PROXIES for m in METHODS} for k in THRESHOLDS}
        sole_risks={str(k):dict(cells=Counter(),boundaries=Counter()) for k in THRESHOLDS}
        sole_gate={str(k):Counter() for k in THRESHOLDS}
        for stamp,left in iex.items():
            windows={k:{p:Counter() for p in rows} for k,rows in risks.items()}
            sole_windows={str(k):Counter() for k in THRESHOLDS}
            right=sip[stamp]
            if any(set(v)!=names for v in (left['minute'],left['native'],right['minute'])):raise ValueError('Foreign direction map')
            mt=totals(names,left['minute']);st=totals(names,right['minute']);qt=totals(selected,left['minute'])
            nt=totals(names,left['native']);nqt=totals(selected,left['native'])
            for s in targets:
                a,b=left['minute'][s],right['minute'][s]
                signs['both_missing' if a is None and b is None else 'iex_missing' if a is None else
                      'sip_missing' if b is None else 'agree' if a==b else 'disagree']+=1
                native=left['native'][s]
                native_signs['both_missing' if native is None and b is None else 'iex_missing' if native is None else
                             'sip_missing' if b is None else 'agree' if native==b else 'disagree']+=1
                n,o,v=counts(names,left['minute'],s,mt)
                _,so,sv=counts(names,right['minute'],s,st)
                qn,qo,qv=counts(selected,left['minute'],s,qt)
                nn,no,nv=counts(names,left['native'],s,nt)
                nq,nqo,nqv=counts(selected,left['native'],s,nqt)
                gate=o>=max(5,ceil(.75*n))
                for k in THRESHOLDS:
                    t=limits[str(k)]; ref=classify(n,so,sv,k)
                    t['sip_'+ref]+=1
                    for proxy,pop,obs,adv in (('iex_minute',n,o,v),('iex_cohort',qn,qo,qv),('iex_native',nn,no,nv),('iex_native_cohort',nq,nqo,nqv)):
                        full=classify(pop,obs,adv,k) if pop else 'unknown'
                        observed='pass' if obs and 100*adv>=k*obs else 'fail' if obs else 'unknown'
                        window=windows[str(k)]
                        window[proxy+'_bounds'][risk_cell(ref,full)]+=1
                        window[proxy+'_observed'][risk_cell(ref,observed)]+=1
                        if proxy=='iex_native' and sole_peer is not None and s in sole_peer[stamp]:
                            if gate:raise ValueError('Sole missing peer cannot pass original peer gate')
                            sole_windows[str(k)][risk_cell(ref,full)]+=1
                            native_gate=no>=max(5,ceil(.75*nn))
                            sg=sole_gate[str(k)]
                            sg['native_coverage_gate_pass']+=int(native_gate)
                            if native_gate and full=='pass':
                                sg['native_gate_pass_ref_'+ref]+=1
                        if ref=='unknown':continue
                        t[proxy+'_bounds_'+('unknown' if full=='unknown' else 'agree' if full==ref else 'disagree')]+=1
                        if obs:
                            t[proxy+'_observed_'+('agree' if observed==ref else 'disagree')]+=1
                            if not gate:t[proxy+'_observed_failed_gate_'+('agree' if observed==ref else 'disagree')]+=1
                        else:t[proxy+'_no_observed_peers']+=1
            for k,rows in windows.items():
                for p,window in rows.items():risk_update(risks[k][p],window)
                if sole_peer is not None:risk_update(sole_risks[k],sole_windows[k])
        result[label]={'direction_pairs':dict(signs),'native_direction_pairs':dict(native_signs),
                       'thresholds':{k:dict(v) for k,v in limits.items()},
                       'directional_risk':{k:{p:risk_report(v) for p,v in rows.items()} for k,rows in risks.items()}}
        if sole_peer is not None:
            result[label]['sole_peer_headroom']={k:{**risk_report(v),
                **{g:sole_gate[k][g] for g in ('native_coverage_gate_pass',*('native_gate_pass_ref_'+s for s in STATES))}}
                for k,v in sole_risks.items()}
    return {'entry_boundaries':len(iex),'groups':result,
            'directional_risk_version':1, 'interpretation':'Known comparisons require identified SIP reference; unresolved candidate passes explicitly retained. Time boundaries are correlated, not independent trials. Sole-peer subset excludes quotes and strategies. IEX native endpoint timing differs; no imputation, trading, or live feed substitution'}


def separated(first,last):
    """Strict interval separation; overlapping nonpoint envelopes abstain."""
    if first is None or last is None:return None
    lo,hi=first;lower,upper=last
    if lower>hi:return 1
    if upper<lo:return -1
    if lo==hi==lower==upper:return 0
    return None


def interval(exact,native):
    if exact is not None:
        if not c.valid(exact):return None,'invalid_minute'
        v=exact['c']
        if c.valid(native) and not native['l']<=v<=native['h']:return None,'native_conflict'
        return (v,v),'exact'
    if not c.valid(native):return None,'native_unavailable'
    return (native['l'],native['h']),'native_envelope'


def range_direction(first,last,native_first,native_last):
    original=c._direction(first,last)
    pure=separated((native_first['l'],native_first['h']) if c.valid(native_first) else None,
                   (native_last['l'],native_last['h']) if c.valid(native_last) else None)
    a,sa=interval(first,native_first);b,sb=interval(last,native_last)
    if original is not None:
        return original,None if 'native_conflict' in (sa,sb) else pure,original,'original_exact_conflict' if 'native_conflict' in (sa,sb) else 'original_exact'
    if 'invalid_minute' in (sa,sb):return None,None,None,'invalid_minute'
    if 'native_conflict' in (sa,sb):return None,None,None,'native_conflict'
    if a is None or b is None:return None,pure,None,'native_unavailable'
    hybrid=separated(a,b)
    return None,pure,hybrid,'range_separated' if hybrid is not None else 'range_overlap'


def quote_hybrid(first,last,first_quote,last_quote):
    """Sign from exact minute anchors and real bid/ask, never imputed bars."""
    original=c._direction(first,last)
    if original is not None:return original,original
    def endpoint(bar,quote):
        if bar is not None:return (bar['c'],bar['c']) if c.valid(bar) else None
        if quote is not None:
            if (not isinstance(quote,(tuple,list)) or len(quote)!=2 or
                    not all(cohort.positive(v) for v in quote) or not quote[0]<quote[1] or quote[1]/quote[0]>1.002):
                raise ValueError('Nonvalidated quote band')
            return tuple(quote)
        return None
    a=endpoint(first,first_quote);b=endpoint(last,last_quote)
    if a is None or b is None:return None,None
    # Midpoint sign is exploratory. Spread-overlap abstention is the stricter
    # alternative; neither is the missing trade direction by definition.
    return (sum(b)>sum(a))-(sum(b)<sum(a)),separated(a,b)


def union_direction(a,b):
    """Use either separated hypothesis; conflicting known signs abstain."""
    if a is None:return b
    if b is None:return a
    return a if a==b else None


def recovery_maps(snapshot,iex,minute,native,quotes=None,decisions=None):
    """Original, native and alternative direction maps. Raw in-memory only."""
    names=set(snapshot['volumes']);out={};quotes=quotes or {};selected=None if decisions is None else {t.isoformat() for t in decisions}
    if selected is not None and not selected<=set(iex):raise ValueError('Foreign sampled boundary')
    for stamp,left in iex.items():
        if selected is not None and stamp not in selected:continue
        t=c.timestamp(stamp);m=left['minute'];n=left['native'];alt={'original_minute':m,'native_close':n,'native_envelope':{},'hybrid_range':{}}
        if selected is not None:
            alt.update({s:{} for s in ('quote_midpoint_hybrid','quote_band_hybrid','range_or_quote_band','range_and_quote_band')})
        for s in names:
            first,last=(minute[s].get(t-16*c.M),minute[s].get(t-c.M))
            a,pure,hybrid,reason=range_direction(first,last,native[s].get(t-20*c.M),native[s].get(t-5*c.M))
            if a!=m[s]:raise ValueError('Original direction changed')
            alt['native_envelope'][s]=pure;alt['hybrid_range'][s]=hybrid
            if selected is not None:
                qa=quotes.get(t-15*c.M,{}).get(s);qb=quotes.get(t,{}).get(s)
                mid,band=quote_hybrid(first,last,qa,qb)
                alt['quote_midpoint_hybrid'][s]=mid;alt['quote_band_hybrid'][s]=band
                # If native/observed exact prices conflict, do not salvage that
                # point with a composite. Quote-only proxy remains separate.
                alt['range_or_quote_band'][s]=a if a is not None else None if reason in ('native_conflict','invalid_minute') else union_direction(hybrid,band)
                alt['range_and_quote_band'][s]=a if a is not None else hybrid if hybrid is not None and hybrid==band else None
        out[stamp]=alt
    return out


def recovery_audit(snapshot,maps,sip,minute=None,native=None,quotes=None,sip_dia=None,through=None):
    """Count distinct observations, unchanged threshold/coverage and joint gaps.

    Delayed SIP is an independent retrospective reference, never a candidate
    input. All benchmark/peer substitutions in this diagnostic are hypotheses;
    current strategy, subsequent outcome and quote/price gates unchanged.
    """
    names=set(snapshot['volumes']);groups={'universe':names,'quality_cohort':set(cohort.rank(snapshot))}
    labels=tuple(next(iter(maps.values()))) if maps else ();need=max(5,ceil(.75*(len(names)-1)))
    if not set(maps)<=set(sip):raise ValueError('Mismatched reference boundaries')
    stats={g:{l:dict(distinct=Counter(),coverage=Counter(),risk={str(k):dict(cells=Counter(),boundaries=Counter()) for k in THRESHOLDS},headroom=Counter(),boundary_rows=[]) for l in labels} for g in groups}
    pair_counts={g:{'original_present':Counter(),'original_missing':Counter()} for g in groups}
    dia=Counter();joint=minute is not None and native is not None and quotes is not None and sip_dia is not None and through is not None
    for stamp,proxies in maps.items():
        if set(proxies)!=set(labels) or any(set(m)!=names or any(v is not None and (type(v) is not int or v not in (-1,0,1)) for v in m.values()) for m in proxies.values()):raise ValueError('Invalid alternate direction map')
        right=sip[stamp]['minute'];original=proxies['original_minute'];t=c.timestamp(stamp)
        if set(right)!=names:raise ValueError('Foreign reference')
        rt=totals(names,right);ats={l:totals(names,v) for l,v in proxies.items()}
        diagnostic=None;dia_alt=False;dia_ref='unknown'
        if joint:
            diagnostic=c.at_decision(snapshot,minute,native,{},t,'iex',through)
            gaps=diagnostic['benchmark_missing'];only_dia=bool(gaps['DIA']) and not any(gaps[s] for s in c.PROXIES if s!='DIA')
            dia['original_benchmark_complete']+=int(not any(gaps.values()));dia['only_dia_missing']+=int(only_dia)
            dia['other_proxy_missing']+=int(not only_dia and any(gaps.values()))
            # Require BOTH fresh quotes for the separate DIA hypothesis.
            qa=quotes.get(t-15*c.M,{}).get('DIA');qb=quotes.get(t,{}).get('DIA')
            _,band=quote_hybrid(None,None,qa,qb)
            if only_dia:
                dia['fresh_quote_pair']+=int(qa is not None and qb is not None);dia['band_direction']+=int(band is not None)
                if band is not None:
                    ref=c._direction(sip_dia.get(t-16*c.M),sip_dia.get(t-c.M))
                    dia_ref='unknown' if ref is None else 'agree' if ref==band else 'disagree';dia['band_reference_'+dia_ref]+=1;dia_alt=True
        for g,targets in groups.items():
            if joint:
                for s in targets:
                    qa=quotes.get(t-15*c.M,{}).get(s);qb=quotes.get(t,{}).get(s)
                    book=pair_counts[g]['original_missing' if original[s] is None else 'original_present']
                    book['expected_pairs']+=1
                    fresh=int(qa is not None)+int(qb is not None)
                    book[{0:'neither_fresh',1:'one_fresh',2:'both_fresh'}[fresh]]+=1
                    if fresh==2:
                        qm,qbnd=quote_hybrid(None,None,qa,qb)
                        for method,value in (('midpoint',qm),('band',qbnd)):
                            if value is None:book[method+'_abstain']+=1;continue
                            for source,ref in (('iex',original[s]),('sip',right[s])):
                                book[method+'_'+source+'_'+('unknown' if ref is None else 'agree' if ref==value else 'disagree')]+=1
                    if original[s] is None:
                        endpoints=sum(c.valid(minute[s].get(ts)) for ts in (t-16*c.M,t-c.M))
                        book['one_original_anchor' if endpoints==1 else 'neither_original_anchor']+=1
            for l,values in proxies.items():
                r=stats[g][l];windows={str(k):Counter() for k in THRESHOLDS};cov_count=0
                # Distinct support measured over the actual group, not N-1 peer repetitions.
                observed=sum(values[s] is not None for s in targets);r['distinct'].update(expected=len(targets),observed=observed,unavailable=len(targets)-observed)
                original_observed=sum(original[s] is not None for s in targets);additions=lost=0;new_gate=lost_gate=0
                for s in targets:
                    v=values[s];ref=right[s];orig=original[s]
                    if orig is None:
                        r['distinct']['original_missing']+=1
                        if v is not None:
                            additions+=1
                            r['distinct']['recovered_proxy']+=1
                            r['distinct']['recovered_ref_'+('unknown' if ref is None else 'agree' if ref==v else 'disagree')]+=1
                    elif v!=orig:
                        r['distinct']['original_changed_or_unavailable']+=1
                        lost+=int(v is None)
                    n,o,a=counts(names,values,s,ats[l]);_,so,sa=counts(names,right,s,rt)
                    gate=o>=need;cov_count+=int(gate)
                    _,original_peers,_=counts(names,original,s,ats['original_minute']);original_gate=original_peers>=need
                    new_gate+=int(gate and not original_gate);lost_gate+=int(original_gate and not gate)
                    new_joint=False;benchmark_repair=False
                    if diagnostic is not None:
                        missing=set(diagnostic['rows'][s]['reasons'])-{'quote_not_sampled'}
                        rest=missing-({'peer_coverage'} if gate else set())
                        r['headroom']['strict_original_complete']+=int(not missing)
                        r['headroom']['additional_peer_only']+=int(bool(missing) and not rest and gate)
                        if dia_alt and 'benchmark_gap' in rest:rest=rest-{'benchmark_gap'};benchmark_repair=True
                        new_joint=bool(missing) and not rest and gate
                        r['headroom']['additional_peer_and_dia']+=int(new_joint and benchmark_repair)
                        r['headroom']['additional_total']+=int(new_joint)
                    for k,window in windows.items():
                        threshold=int(k);reference=classify(n,so,sa,threshold);state=classify(n,o,a,threshold) if gate else 'unknown'
                        window[risk_cell(reference,state)]+=1
                        if new_joint and state=='pass':
                            rr='fail' if reference=='fail' or benchmark_repair and dia_ref=='disagree' else 'unknown' if reference=='unknown' or benchmark_repair and dia_ref=='unknown' else 'pass'
                            r['headroom']['new_context_pass_'+k+'_ref_'+rr]+=1
                r['coverage']['target_gate_pass']+=cov_count;r['coverage']['target_slots']+=len(targets)
                r['coverage']['incremental_gate_pass']+=new_gate;r['coverage']['lost_gate_pass']+=lost_gate
                r['coverage']['all_targets_gate_pass_boundaries']+=int(cov_count==len(targets))
                r['coverage']['full_market_distinct_deficit']+=max(0,need+1-ats[l][1])
                r['coverage']['full_market_min_observed']=min(r['coverage'].get('full_market_min_observed',len(names)),ats[l][1])
                r['coverage']['full_market_max_observed']=max(r['coverage']['full_market_max_observed'],ats[l][1])
                r['boundary_rows'].append(dict(time=stamp,distinct_observed=observed,original_observed=original_observed,
                    added=additions,lost=lost,full_market_observed=ats[l][1],target_gate_pass=cov_count,
                    incremental_gate_pass=new_gate,lost_gate_pass=lost_gate,
                    breadth_pass={k:sum(v for cell,v in window.items() if cell.endswith('_proxy_pass')) for k,window in windows.items()},
                    false_pass={k:window['ref_fail_proxy_pass'] for k,window in windows.items()},
                    unresolved_pass={k:window['ref_unknown_proxy_pass'] for k,window in windows.items()}))
                for k,window in windows.items():risk_update(r['risk'][k],window)
    return dict(entry_boundaries=len(maps),required_other_peers=need,required_distinct_for_all_targets=need+1,
                groups={g:dict(symbols=len(groups[g]),alternatives={l:dict(distinct=dict(r['distinct']),coverage=dict(r['coverage']),
                    directional_risk={k:risk_report(v) for k,v in r['risk'].items()},joint_headroom=dict(r['headroom']) if joint else None,
                    boundary_rows=r['boundary_rows']) for l,r in v.items()}) for g,v in stats.items()},
                dia_joint_context=dict(dia) if joint else None,
                quote_pair_support={g:{k:dict(v) for k,v in books.items()} for g,books in pair_counts.items()} if joint else None,
                caveat='Counterfactual data completeness and bounded breadth only. No original bars or volume replaced; no quotes, strategy rules, orders, or profit evaluated. Retrospective SIP is not live execution data.')


def temporal_detail(snapshot,left,right,minute,native):
    """Exact per-boundary reasons, on existing transient data only.

    A valid trade-price anchor is distinct from a native OHLC envelope.
    Aggregate reasons are mutually exclusive. No row identity or price is
    retained, and delayed SIP is reference-only. No extra data requests.
    """
    names=set(snapshot['volumes'])
    groups={'universe':names,'quality_cohort':set(cohort.rank(snapshot))}
    if set(left)!=set(right):raise ValueError('Unmatched temporal boundaries')
    if not names<=set(minute) or not names<=set(native):raise ValueError('Unmatched roster')
    out={g:[] for g in groups}
    def state(row):
        return 'valid' if c.valid(row) else 'absent' if row is None else 'invalid'
    for stamp,values in left.items():
        t=c.timestamp(stamp);ref=right[stamp]['minute']
        if set(ref)!=names or any(set(values[k])!=names for k in ('minute','native')):
            raise ValueError('Unmatched temporal directions')
        reasons={}
        for s in names:
            first,last=minute[s].get(t-16*c.M),minute[s].get(t-c.M)
            fn,ln=native[s].get(t-20*c.M),native[s].get(t-5*c.M)
            original,_,hybrid,why=range_direction(first,last,fn,ln)
            if original!=values['minute'][s] or c._direction(fn,ln)!=values['native'][s]:
                raise ValueError('Temporal direction disagrees with original')
            match='unavailable' if hybrid is None else 'unknown' if ref[s] is None else 'agree' if hybrid==ref[s] else 'disagree'
            reasons[s]=(state(first)+'_'+state(last),why,values['native'][s] is not None and hybrid is None,ref[s] is not None,match)
        for g,roster in groups.items():
            anchors=Counter();why=Counter();matches=Counter();native_unresolved=0;sip_observed=0
            for s in roster:
                a,r,n,so,m=reasons[s]
                anchors[a]+=1;why[r]+=1;native_unresolved+=int(n);sip_observed+=int(so);matches[m]+=1
            if sum(why.values())!=len(roster):raise ValueError('Temporal denominator')
            out[g].append(dict(time=stamp,symbols=len(roster),anchor_pairs=dict(anchors),range_reasons=dict(why),
                native_close_observed_hybrid_unresolved=native_unresolved,sip_minute_observed=sip_observed,hybrid_reference=dict(matches)))
    return dict(entry_boundaries=len(left),groups=out,
                caveat='Exact aggregate endpoint and separation reasons; reference only. No strategy or live-feed substitution.')


def temporal_quote_detail(snapshot,maps,states):
    """Group-level quote endpoint availability by sampled decision time.

    Reuse the exact already-validated request states. Split original-missing
    pairs from already available prices; pooled counts hide time-of-day gaps.
    No additional requests, raw quotes, individual names or price marks.
    """
    names=set(snapshot['volumes']);groups={'universe':names,'quality_cohort':set(cohort.rank(snapshot))}
    statuses={'fresh','no_prior_quote','ambiguous_latest_quote','invalid_quote','wide_quote','not_requested','incomplete_batch','request_error'}
    out={g:[] for g in groups}
    for stamp,alts in maps.items():
        t=c.timestamp(stamp);before,after=states[t-15*c.M],states[t]
        if set(before)!=names|{'DIA'} or set(after)!=names|{'DIA'} or (set(before.values())|set(after.values()))-statuses:
            raise ValueError('Foreign temporal quote states')
        for g,roster in groups.items():
            row=dict(time=stamp,symbols=len(roster))
            for label,subset in (('all',roster),('original_missing',{s for s in roster if alts['original_minute'][s] is None})):
                row[label]=dict(pairs=len(subset),first=dict(Counter(before[s] for s in subset)),last=dict(Counter(after[s] for s in subset)),
                    both_fresh=sum(before[s]==after[s]=='fresh' for s in subset),
                    quote_band_observed=sum(alts['quote_band_hybrid'][s] is not None for s in subset),
                    combined_observed=sum(alts['range_or_quote_band'][s] is not None for s in subset))
            out[g].append(row)
    return dict(sampled_boundaries=len(maps),groups=out,
                caveat='Sampled times only. Original-missing paired endpoint counts are not execution price or trade evidence.')


ENDPOINT_ALTERNATIVES=('original_minute','range_or_quote_band','endpoint_complement')


def endpoint_hull(exact,native,quote):
    """Context interval at one endpoint; never create a missing minute bar.

    A valid exact minute anchor remains exact. Otherwise use the outward hull
    of observed native and strict quote intervals, NOT their intersection:
    they describe different observations, not guaranteed bounds on one latent
    price. Missing native and fresh quote can complement each other.
    """
    a,status=interval(exact,native)
    if status in ('invalid_minute','native_conflict'):return None,status
    if quote is not None:
        if (not isinstance(quote,(tuple,list)) or len(quote)!=2 or
                not all(cohort.positive(v) for v in quote) or
                not quote[0]<quote[1] or quote[1]/quote[0]>1.002):
            raise ValueError('Nonvalidated strict endpoint quote')
    if status=='exact':return a,status
    if a is None:return (tuple(quote),'quote_only') if quote is not None else (None,'missing')
    if quote is None:return a,'native_only'
    return (min(a[0],quote[0]),max(a[1],quote[1])),'hull'


def endpoint_complement(snapshot,baseline,sip,minute,native,quotes,sip_dia,through):
    """One explicit research challenger on the existing three quote samples.

    Baseline known directions unchanged. Add only a genuinely complementary
    native/strict-quote pair if the conservative hulls separate, when the
    baseline abstained because one native anchor was unavailable. Native/
    quote contradictions and malformed minute anchors remain abstentions.
    No extra requests, price imputation, stale quote or spread change.
    """
    names=set(snapshot['volumes']);groups={'universe':names,'quality_cohort':set(cohort.rank(snapshot))}
    maps={};delta={g:[] for g in groups}
    for stamp,alt in baseline.items():
        t=c.timestamp(stamp);ref=sip[stamp]['minute']
        if set(ref)!=names or any(set(alt[l])!=names for l in ('original_minute','hybrid_range','quote_band_hybrid','range_or_quote_band')):
            raise ValueError('Foreign endpoint roster')
        values={};added={}
        for s in names:
            orig=alt['original_minute'][s];control=alt['range_or_quote_band'][s]
            first,last=minute[s].get(t-16*c.M),minute[s].get(t-c.M)
            fn,ln=native[s].get(t-20*c.M),native[s].get(t-5*c.M)
            qa,qb=quotes.get(t-15*c.M,{}).get(s),quotes.get(t,{}).get(s)
            actual,_,nh,why=range_direction(first,last,fn,ln)
            _,qh=quote_hybrid(first,last,qa,qb)
            expected=actual if actual is not None else None if why in ('native_conflict','invalid_minute') else union_direction(nh,qh)
            if actual!=orig or control!=expected or nh!=alt['hybrid_range'][s] or qh!=alt['quote_band_hybrid'][s]:
                raise ValueError('Endpoint control identity changed')
            values[s]=control
            if control is not None or why!='native_unavailable' or nh is not None or qh is not None:continue
            a,sa=endpoint_hull(first,fn,qa);b,sb=endpoint_hull(last,ln,qb)
            # Both endpoints need real observations. One truly quote-only
            # endpoint and native evidence in the other establish complement.
            if not ((sa=='quote_only' and sb in ('native_only','hull')) or (sb=='quote_only' and sa in ('native_only','hull'))):continue
            v=separated(a,b)
            if v is None:continue
            values[s]=v
            added[s]=('first_quote_only' if sa=='quote_only' else 'last_quote_only',
                      'unknown' if ref[s] is None else 'agree' if ref[s]==v else 'disagree')
        maps[stamp]={'original_minute':alt['original_minute'],'range_or_quote_band':alt['range_or_quote_band'],'endpoint_complement':values}
        for g,roster in groups.items():
            newly={s:added[s] for s in roster if s in added}
            delta[g].append(dict(time=stamp,symbols=len(roster),
                baseline_unavailable=sum(alt['range_or_quote_band'][s] is None for s in roster),
                additional=len(newly),source= dict(Counter(a for a,b in newly.values())),
                reference=dict(Counter(b for a,b in newly.values()))))
    return dict(version='strict_endpoint_complement_v1',evaluation=recovery_audit(snapshot,maps,sip,minute,native,quotes,sip_dia,through),
                incremental=delta,caveat='Context only; fixed original and baseline observations preserved. Additional directions are not true missing trade prices, fills or profitability. Delayed SIP reference only.')
