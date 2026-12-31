"""Offline session review for rolling monitoring, not a new trading arm.

Validate a complete prefix of the fixed decision clock, retaining missing
anchors and unobserved outcomes. Reports include aggregate counts only;
caller must authenticate input receipts and captured-through chronology.
No live transport, raw retention, or change to original holdout.
"""
from collections import Counter
from bot2_data_confidence import timestamp
from bot2_rolling_top50 import RollingTop50,TARGET,VERSION,M
from bot2_target_watermark import MODES

REVIEW_VERSION='rolling_top50_session_review_v1'


def _keyed(rows,allowed,through):
    if not isinstance(rows,dict) or len(rows)>len(allowed):raise ValueError('invalid bounded receipt map')
    out={}
    for key,value in rows.items():
        d=timestamp(key)
        if d not in allowed or d>through or d in out:raise ValueError('future, duplicate or foreign receipt time')
        out[d]=value
    return out


def review(snapshot,published,prior_dates,captured_through,anchors,target_history=None,*,
           mature_references=None,reference_audit_at=None,promotion_audit=False):
    """Consume only timely, caller-authenticated observations.

    One slot per due decision including missing ones; after-cutoff input
    receipts cannot be backdated. Captured-through is a caller-supplied
    observation boundary, not proof a provider archive is complete/closed.
    """
    e=RollingTop50(snapshot,published,prior_dates)
    through=timestamp(captured_through)
    if not timestamp(e.p['selection_published'])<=through<=e.c:raise ValueError('invalid session capture boundary')
    a=_keyed(anchors,e.anchors,through)
    h=_keyed({} if target_history is None else target_history,e.decisions,through)
    if any(v is not None and (not isinstance(v,dict) or set(v)-{'moomoo','iex'}) for v in a.values()):
        raise ValueError('malformed anchor envelope')
    due=tuple(d for d in e.decisions if d<=through)
    # Optional separate late-reference audit. This does not change the
    # selector, the feature cutoff, or any original output without inputs.
    reference_enabled=mature_references is not None or reference_audit_at is not None
    if reference_enabled:
        if reference_audit_at is None:raise ValueError('reference audit time required')
        audit=timestamp(reference_audit_at)
        if not through<=audit<=e.c+M:raise ValueError('invalid late reference audit boundary')
        refs=_keyed({} if mature_references is None else mature_references,e.decisions,through)
        from bot2_rolling_reference_review import review_decision,summarize_references
        ref_rows=[]
    if type(promotion_audit) is not bool:raise ValueError('promotion audit must be explicit boolean')
    promotion=None
    if promotion_audit:
        from bot2_promotion_confidence import PromotionAudit
        promotion=PromotionAudit(e)
    slots=[];summary=Counter(dict(due_slots=0,expected_targets=0,selected=0,shortfall=0,
        full50_slots=0,no_rankable_slots=0,paired_market_symbols=0,expected_market_symbols=0,
        full_market_376_slots=0,all_benchmarks_slots=0,fixed50_rankable=0,rolling_fixed_overlap=0,
        both_anchor_envelopes_supplied=0,target_receipt_slots=0,missing_target_receipt_slots=0,
        transitions=0,added=0,removed=0));sources=Counter();reason=Counter();joint={}
    for source,mode in MODES:
        joint[source+'/'+mode]={g:Counter() for g in ('rolling50','fixed50','original26','promoted')}
    prior_selected=None
    # Within each due slot process all prior anchors in chronological order,
    # including explicit missing anchors; no repeat or retry per anchor.
    index=0
    for d in due:
        while index<len(e.anchors) and e.anchors[index]<=d:
            t=e.anchors[index];v=a.get(t) or {}
            e.record(t,v.get('moomoo'),v.get('iex'));index+=1
        s=e.refresh(d);m=e.target_history(d,h.get(d))
        if promotion is not None:
            promotion.observe(d,h.get(d),reference=refs.get(d) if reference_enabled else None,
                reference_audit_at=audit if reference_enabled else None)
        if reference_enabled:
            ref_rows.append(review_decision(e,d,audit,refs.get(d),target_records=h.get(d)))
        selected=set(s['selected']);first=prior_selected is None
        added=len(selected-prior_selected) if not first else None
        removed=len(prior_selected-selected) if not first else None
        summary.update(due_slots=1,expected_targets=TARGET,selected=s['selected_count'],
            shortfall=s['shortfall'],full50_slots=int(s['selected_count']==TARGET),
            no_rankable_slots=int(s['selected_count']==0),
            paired_market_symbols=s['full_market_paired'],expected_market_symbols=500,
            full_market_376_slots=int(s['full_market_paired']>=376),
            all_benchmarks_slots=int(s['benchmark_context_directions']==4),
            fixed50_rankable=s['fixed50_rankable'],rolling_fixed_overlap=s['overlap_fixed50'],
            both_anchor_envelopes_supplied=int(a.get(d) is not None and a.get(d-15*M) is not None),
            target_receipt_slots=int(m['groups'] is not None),
            missing_target_receipt_slots=int(m['groups'] is None))
        if not first:summary.update(transitions=1,added=added,removed=removed)
        sources.update(s['selected_source_counts']);reason.update(s['rankable_by_reason'])
        # No identities, prices, raw receipts or return/outcome claims in this report.
        row={k:s[k] for k in ('cutoff','status','selected_count','shortfall','selected_sha256',
            'full_market_paired','benchmark_context_directions','peer_gate_pass_selected',
            'fixed50_rankable','overlap_fixed50','rankable_by_reason','selected_source_counts')}
        row.update(added_since_previous_due=added,removed_since_previous_due=removed,
            target_status=m['status'],target_joint=None if m['groups'] is None else
                {key:v['joint'] for key,v in m['groups'].items()})
        slots.append(row);prior_selected=selected
        for key,groups in joint.items():
            for g,acc in groups.items():
                expected=TARGET if g.endswith('50') else 26 if g=='original26' else len(s['added'])
                acc['expected']+=expected
                if m['groups'] is None:acc['unavailable_inputs']+=expected;continue
                f=m['groups'][key]['joint'][g];acc['target_slots_with_receipt_input']+=expected
                acc['joint_context_only']+=f['stages']['peer_coverage']
                acc['shape']+=f['stages']['shape']
    if summary['selected']+summary['shortfall']!=len(due)*TARGET:raise AssertionError('watchlist denominator')
    result=dict(version=REVIEW_VERSION,selector=VERSION,session=e.p['session'],snapshot_id=e.p['snapshot_id'],
        captured_through=through.isoformat(),window_status='closed_window' if through==e.c else 'partial_window',
        independent_capture_provenance_required=True,planned_decisions=len(e.decisions),due_decisions=len(due),
        not_yet_due_decisions=len(e.decisions)-len(due),supplied_anchors=len(a),
        expected_anchors_through=sum(t<=through for t in e.anchors),
        absent_or_null_anchor_envelopes=sum(t<=through and a.get(t) is None for t in e.anchors),
        summary=dict(summary),selected_source_counts=dict(sources),rankability_reasons=dict(reason),
        joint={k:{g:dict(v) for g,v in groups.items()} for k,groups in joint.items()},
        slots=slots,raw_values_retained=False,actual_outcomes_available=False,
        independent_mature_reference_verified=False,strategy_profitability_verified=False,execution_admitted=False,network_calls=0,orders_submitted=0)
    if reference_enabled:
        result['mature_reference_audit']=summarize_references(ref_rows,audit)
    if promotion is not None:result['promotion_continuity_audit']=promotion.summary()
    return result
