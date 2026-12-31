"""Prospective rolling50 context falsification, offline and aggregate only.

Score locked rolling50, prior-fixed50, original26 and newly promoted targets
on the SAME decision and later mature SIP reference. Never select or rerank
with reference data; the existing selector and fixed 24-arm trading holdout
are unchanged. Reference receipts require independent caller authentication.
"""
from collections import Counter
from bot2_data_confidence import timestamp
from bot2_rolling_top50 import RollingTop50, TARGET
from bot2_joint_context_pilot import _sip, M
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import totals, counts, classify, risk_cell, CELLS, THRESHOLDS
from bot2_crossfeed_asof import _dt, _index, _at
from bot2_target_watermark import _support, MODES

VERSION='rolling_top50_mature_reference_v1'


def _partition(names, expected, signs, refs):
    p=Counter(dict(roster_shortfall=expected-len(names),agree=0,disagree=0,
                   context_missing=0,reference_missing=0,both_missing=0))
    for s in names:
        x,y=signs[s],refs[s]
        p['both_missing' if x is None and y is None else
          'context_missing' if x is None else 'reference_missing' if y is None
          else 'agree' if x==y else 'disagree']+=1
    if sum(p.values())!=expected:raise AssertionError('direction partition')
    return dict(p)


def _risk(engine,names,signs,refs,*,shape=None):
    """Measure original target-excluded bounds, never count missing as pass."""
    full=totals(engine.roster,signs);after=totals(engine.roster,refs)
    _,fresh=engine._last_context
    benchmarks=all(signs[s] is not None for s in BENCHMARKS)
    cells={str(k):Counter({v:0 for v in CELLS}) for k in THRESHOLDS}
    qualified=0
    for s in names:
        n,o,u=counts(engine.roster,signs,s,full)
        # Context-only mode and joint-shape mode use the same original
        # denominator. In joint mode, require exactly the existing funnel.
        ready=o>=375 and (shape is None or
            (s in shape and s in fresh and signs[s] is not None and benchmarks))
        if not ready:continue
        qualified+=1
        for k in THRESHOLDS:
            state=classify(n,o,u,k)
            ref=classify(*counts(engine.roster,refs,s,after),k)
            cells[str(k)][risk_cell(ref,state)]+=1
    return dict(qualified=qualified,risk={k:dict(v) for k,v in cells.items()})


def review_decision(engine,decision,audit_at,sip=None,*,target_records=None):
    """Review only the current locked refresh, without changing engine state.

    Mature SIP is a reference for direction, not executable BBO or target
    OHLCV. A missing reference pair remains unknown, including for every
    favorable observed breadth state. Empty/missing target records are
    distinguished, and joint risk is scored only on the exact shape funnel.
    """
    if not isinstance(engine,RollingTop50):raise ValueError('rolling selector required')
    d,a=map(timestamp,(decision,audit_at))
    if engine._last_refresh!=d or not d<=a<=engine.c+M:
        raise ValueError('exact latest decision and bounded audit required')
    matured=a>=d+20*M
    if sip is not None and (not matured or not isinstance(sip,(tuple,list)) or len(sip)!=2):
        raise ValueError('immature or unpaired reference')
    names=engine.roster+BENCHMARKS
    refs={s:None for s in names} if sip is None else _sip(sip,engine.p,d,a)
    signs,_=engine._last_context
    groups={'universe':(engine.roster,500),'rolling50':(engine._selected,TARGET),
            'fixed50':(engine.fixed50,TARGET),'original26':(engine.p['original_cohort'],26),
            'promoted':(engine._last['added'],len(engine._last['added']))}
    out={label:dict(expected=expected,selected=len(ss),
                    direction_partition=_partition(ss,expected,signs,refs),
                    **_risk(engine,ss,signs,refs)) for label,(ss,expected) in groups.items()}
    # Use the existing predecision target validation first; compute the
    # same shape set in memory only and assert the exact funnel matches.
    shape_check=engine.target_history(d,target_records)
    joint=None
    if shape_check['groups'] is not None:
        targets=set(engine._selected)|set(engine.fixed50)|set(engine.p['original_cohort'])
        rows=[dict(r,source='moomoo_kline') if r['source']=='moomoo_cur_kline' else r
              for r in target_records]
        o,c,cut=map(_dt,(engine.o,engine.c,d));idx,_=_index(rows,targets,o,c,cut)
        n=int((cut-M-o)//M);joint={}
        for src,mode in MODES:
            key=src+'/'+mode;internal='moomoo_kline' if src=='moomoo_cur_kline' else src
            shape={s for s in targets if _support([_at(idx,internal,s,o+j*M,mode,cut)
                                                   for j in range(n)])['original_shape_inputs']}
            joint[key]={}
            for group,(ss,_) in groups.items():
                if group=='universe':continue
                risk=_risk(engine,ss,signs,refs,shape=shape)
                if risk['qualified']!=shape_check['groups'][key]['joint'][group]['stages']['peer_coverage']:
                    raise AssertionError('joint reference denominator differs from locked funnel')
                joint[key][group]=risk
    return dict(version=VERSION,session=engine.p['session'],snapshot_id=engine.p['snapshot_id'],
                decision=d.isoformat(),audit_at=a.isoformat(),selected_sha256=engine._last['selected_sha256'],
                reference_status='supplied_mature' if sip is not None else
                    'missing_mature' if matured else 'not_yet_mature',
                reference_pairs=sum(refs[s] is not None for s in engine.roster),
                reference_expected=500,groups=out,
                benchmark_direction_partition=_partition(BENCHMARKS,4,signs,refs),
                target_status=shape_check['status'],joint=joint,
                caller_authentication_required=True,selection_changed=False,
                actual_trade_outcomes_available=False,execution_admitted=False,
                raw_values_retained=False,network_calls=0,orders_submitted=0)


def summarize_references(rows,audit_at):
    """Keep boundary-level errors distinct from correlated target-slot counts.

    All rows must be from one unique ordered decision sequence and same
    frozen roster. No aggregation across unknown/unobserved sessions.
    """
    if not isinstance(rows,(tuple,list)) or len(rows)>64:
        raise ValueError('bounded regular session rows required')
    audit=timestamp(audit_at)
    if rows:
        dates=[timestamp(r['decision']) for r in rows]
        if (dates!=sorted(set(dates)) or len({r['session'] for r in rows})!=1 or
            len({r['snapshot_id'] for r in rows})!=1 or
            any(r['version']!=VERSION or timestamp(r['audit_at'])!=audit for r in rows)):
            raise ValueError('unmatched or duplicate decisions')
    def add(out,label,stat):
        acc=out.setdefault(label,dict(qualified_slots=0,with_qualified_boundaries=0,
            cells={str(k):Counter() for k in THRESHOLDS},
            false_pass_boundaries=Counter(),unresolved_pass_boundaries=Counter(),
            confirmed_pass_boundaries=Counter()))
        acc['qualified_slots']+=stat['qualified']
        acc['with_qualified_boundaries']+=int(stat['qualified']>0)
        for k,v in stat['risk'].items():
            acc['cells'][k].update(v)
            for a,key in (('false_pass_boundaries','ref_fail_proxy_pass'),
                          ('unresolved_pass_boundaries','ref_unknown_proxy_pass'),
                          ('confirmed_pass_boundaries','ref_pass_proxy_pass')):
                acc[a][k]+=int(v[key]>0)
    groups={};joint={}
    for r in rows:
        for g,v in r['groups'].items():add(groups,g,v)
        for lane,group in (r['joint'] or {}).items():
            for g,v in group.items():add(joint.setdefault(lane,{}),g,v)
    return dict(version=VERSION,session=rows[0]['session'] if rows else None,
        due_boundaries=len(rows),reference_status_counts=dict(Counter(r['reference_status'] for r in rows)),
        with_any_reference_pairs=sum(r['reference_pairs']>0 for r in rows),
        reference_pairs=sum(r['reference_pairs'] for r in rows),expected_reference_pairs=500*len(rows),
        target_receipt_boundaries=sum(r['joint'] is not None for r in rows),
        groups=groups,joint=joint,slots=rows,independent_session_count=None,
        target_slots_are_correlated=True,caller_authentication_required=True,
        trading_evidence_available=False,execution_admitted=False)
