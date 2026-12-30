"""Bot 2 data-only intersection diagnostic, separate from all trading rules.

Match the exact pre-open 500/26 roster and decision cutoff, not separately
aggregated completeness counts. Provider receipts must be authenticated by
the caller's data-only adapter; no transport, order, credential, or inference
of live availability from retrospective bars. All raw inputs stay in memory.
"""
from collections import Counter
from bot2_crossfeed_asof import _dt,_index,_at,M
from bot2_target_watermark import _support,MODES
from bot2_joint_context_pilot import _scope,_mm,_iex,_sip,QAGE
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import separated,totals,counts,classify,THRESHOLDS
from bot2_dia_quote_clock import plan
from bot2_monitoring_ladder import plan as tier_plan,TIERS

VERSION='joint_target_context_input_v1'


def review(snapshot,published,prior_dates,decision,audit_at,moomoo,iex,target_records,*,sip=None,tier=26):
    """Fixed 0s context and same-source exact/60s watermark lanes.

    A peer coverage count does not prove its intersection with target data.
    For each lane, require the same target's completed minute shape, fresh
    narrow IEX context quote, own observed direction, all four benchmark
    context signs, and 375 of 499 other peers. Report identified directional
    passes by original thresholds, not a trading/technical pattern pass.
    Exact SPY volatility, native confirmation and same-source prior RVOL
    remain separate unverified requirements. SIP is an optional later audit
    only, never affects the predecision counts. Missing records stay missing.
    """
    p,d=_scope(snapshot,published,prior_dates,decision);o,c,a=map(_dt,(p['opening'],p['closing'],audit_at))
    if d not in plan(snapshot)[0] or not d<=a<=c+M:
        raise ValueError('unmatched exact decision or audit')
    if any(not isinstance(x,(tuple,list)) or len(x)!=2 for x in (moomoo,iex)):
        raise ValueError('two fixed context anchors required')
    if type(tier) is not int or tier not in TIERS:raise ValueError('unsupported research tier')
    ladder=tier_plan(snapshot,published,prior_dates);selected=ladder['tiers'][str(tier)]
    roster=tuple(p['ranked']);cohort=tuple(selected['names']);allnames=roster+BENCHMARKS
    left=_mm(moomoo[0],p,d-15*M,d-15*M);right=_mm(moomoo[1],p,d,d)
    il,_=_iex(iex[0],p,d-15*M,d-15*M);ir,_=_iex(iex[1],p,d,d)
    signs={};states=Counter()
    for s in allnames:
        x,y=left.get(s),right.get(s);u,v=il.get(s),ir.get(s)
        mm=(y[1]>x[1])-(y[1]<x[1]) if x and y and max(x[0],y[0])<=QAGE else None
        ix=separated(u[1],v[1]) if u and v and max(u[0],v[0])<=QAGE else None
        if mm is None and ix is None:sg=None;state='both_missing'
        elif mm is None:sg=ix;state='iex_only'
        elif ix is None:sg=mm;state='moomoo_only'
        elif mm==ix:sg=ix;state='agree'
        else:sg=None;state='conflict'
        signs[s]=sg
        if s in roster:states[state]+=1
    total=totals(roster,signs);bcount=sum(signs[s] is not None for s in BENCHMARKS)
    after=None;after_total=None
    if sip is not None:
        if not isinstance(sip,(tuple,list)) or len(sip)!=2:raise ValueError('two independent reference anchors')
        # The SIP adapter validates actual read time, labels, scope and pages.
        after=_sip(sip,p,d,a);after_total=totals(roster,after)
    result=dict(version=VERSION,session=p['session'],decision=d.isoformat(),snapshot_id=p['snapshot_id'],
        full_market_paired=total[1],market_pair_partition=dict(states),required_for_every_target=376,
        required_other_peers=375,benchmark_context_directions=bcount,expected_benchmark_context_directions=4,
        direction_context_only=True,prior_RVOL_verified=False,native_confirmation_verified=False,
        exact_benchmark_volatility_verified=False,execution_quote_verified=False,execution_admitted=False,
        orders_submitted=0,network_calls=0,raw_values_retained=False,
        target_receipts_status='unavailable' if target_records is None else 'provided',
        target_tier=tier,selected_targets=len(cohort),prior_roster_shortfall=selected['shortfall'],
        target_roster_sha256=selected['sha256'])
    if target_records is None:
        return dict(result,status='target_receipts_unavailable',lanes=None)
    if not isinstance(target_records,(list,tuple)) or len(target_records)>tier*390*12 or any(
            not isinstance(r,dict) or r.get('symbol') not in cohort or
            r.get('source') not in ('iex','moomoo_cur_kline') for r in target_records):
        raise ValueError('foreign or unbounded target inputs')
    indexed=[dict(r,source='moomoo_kline') if r['source']=='moomoo_cur_kline' else r for r in target_records]
    idx,timing=_index(indexed,set(cohort),o,c,a);lanes={}
    for back in (0,1):
        end=d-back*M;n=int((end-o)//M);by_source={}
        for src,mode in MODES:
            key=src+'/'+mode;internal='moomoo_kline' if src=='moomoo_cur_kline' else src
            stage=Counter(dict(expected_targets=tier,shape=0,shape_and_quote=0,shape_quote_own_direction=0,
                               shape_quote_own_benchmarks=0,joint_peer_coverage=0))
            breadth={str(k):Counter(dict(pass_count=0,fail_count=0,unknown_count=0,
                                           reference_confirmed=0,reference_disagree=0,reference_unknown=0)) for k in THRESHOLDS}
            # Disjoint first missing-input reasons, no marginal multiplication.
            blocks=Counter(prior_roster_shortfall=selected['shortfall'])
            for s in cohort:
                rows=[_at(idx,internal,s,o+j*M,mode,d) for j in range(n)]
                if not _support(rows)['original_shape_inputs']:
                    blocks['target_shape']+=1;continue
                stage['shape']+=1
                q=ir.get(s)
                if q is None or q[0]>QAGE or q[1] is None:
                    blocks['target_context_quote']+=1;continue
                stage['shape_and_quote']+=1
                if signs[s] is None:
                    blocks['own_direction']+=1;continue
                stage['shape_quote_own_direction']+=1
                if bcount!=4:
                    blocks['benchmark_context']+=1;continue
                stage['shape_quote_own_benchmarks']+=1
                peers,observed,up=counts(roster,signs,s,total)
                if observed<375:
                    blocks['peer_coverage']+=1;continue
                stage['joint_peer_coverage']+=1;blocks['joint_context_only']+=1
                for k in THRESHOLDS:
                    state=classify(peers,observed,up,k);v=breadth[str(k)];v[state+'_count']+=1
                    if state=='pass':
                        ref='unknown' if after is None else classify(*counts(roster,after,s,after_total),k)
                        v['reference_confirmed' if ref=='pass' else 'reference_disagree' if ref=='fail' else 'reference_unknown']+=1
            if sum(blocks.values())!=tier:raise AssertionError('target partition')
            by_source[key]=dict(stages=dict(stage),first_block=dict(blocks),
                                conditional_breadth={k:dict(v) for k,v in breadth.items()})
        lanes['exact_0s' if back==0 else 'closed_minute_watermark']=dict(feature_age_seconds=60*back,groups=by_source)
    return dict(result,status='diagnostic_only',lanes=lanes,timing=timing,
                independent_reference_supplied=sip is not None,
                independent_reference_stock_pairs=None if after_total is None else after_total[1])


def review_ladder(snapshot,published,prior_dates,decision,audit_at,moomoo,iex,target_records,*,sip=None):
    """Compare nested fixed cohorts against SAME actual receipts, never refetch.

    The largest predeclared tier determines the permitted raw target scope;
    unobserved targets remain missing. Each tier uses the original 500 peers.
    """
    p=tier_plan(snapshot,published,prior_dates);names=set(p['screen_names'])
    if target_records is not None and (not isinstance(target_records,(list,tuple)) or
        len(target_records)>250*390*12 or any(not isinstance(r,dict) or r.get('symbol') not in names or
        r.get('source') not in ('iex','moomoo_cur_kline') for r in target_records)):
        raise ValueError('foreign or unbounded ladder target records')
    results={}
    for n in TIERS:
        chosen=set(p['tiers'][str(n)]['names'])
        rows=None if target_records is None else [r for r in target_records if r['symbol'] in chosen]
        results[str(n)]=review(snapshot,published,prior_dates,decision,audit_at,moomoo,iex,rows,sip=sip,tier=n)
    return dict(version='joint_monitoring_ladder_v1',session=p['session'],tiers=results,
                active_research_tier=26,execution_admitted=False,network_calls=0,orders_submitted=0)
