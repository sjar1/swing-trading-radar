"""Proposed Bot 2 early-checkpoint feasibility, strictly offline.

Counts due causal observation windows; never treats a scheduled checkpoint,
a late historical read, or calendar time alone as evidence of live coverage.
Does not change any collector, selector, workflow, or active schedule.
"""
from bot2_data_confidence import timestamp
from bot2_ranked_data_challenger import freeze
from bot2_dia_quote_clock import plan as decision_clock, M

VERSION='early_checkpoint_feasibility_v1'


def plan(snapshot,published,prior_dates):
    p=freeze(snapshot,published,prior_dates)
    o,c=map(timestamp,(p['opening'],p['closing']))
    pub=timestamp(p['selection_published'])
    decisions,anchors=decision_clock(snapshot)
    checkpoints=(('proposed_preopen',o-15*M),('proposed_opening',o+15*M),
                 ('proposed_first_comprehensive',o+35*M),
                 ('existing_morning',o+57*M),('existing_midday',o+237*M),
                 ('existing_close',c+35*M))
    rows=[]
    for label,t in checkpoints:
        due=tuple(d for d in decisions if d<=t)
        mature=tuple(d for d in due if d+20*M<=t)
        known=pub<=t
        rows.append(dict(checkpoint=label,at=t.isoformat(),frozen_available=known,
            due_anchors=sum(a<=t for a in anchors),due_decisions=len(due),
            mature_reference_opportunities=len(mature),
            due_but_not_mature=len(due)-len(mature),
            latest_due_decision=due[-1].isoformat() if due else None,
            first_decision_possible=known and bool(due),
            actual_live_receipts_verified=False,
            late_capture_cannot_reconstruct_receipt=True))
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],
        frozen_publication=pub.isoformat(),first_anchor=anchors[0].isoformat() if anchors else None,
        first_decision=decisions[0].isoformat() if decisions else None,
        first_mature_reference_time=(decisions[0]+20*M).isoformat() if decisions else None,
        planned_anchors=len(anchors),planned_decisions=len(decisions),checkpoints=rows,
        timing_only=True,live_data_ready=False,workflow_changed=False,
        execution_admitted=False,network_calls=0,orders_submitted=0)
