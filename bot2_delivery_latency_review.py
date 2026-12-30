"""Research-only faster fallback and matched-window latency sensitivity.

No workflow calls, network access, credentials, orders, or automatic activation.
The original gate and serialized attempt policy remain the safety authority.
"""
from datetime import datetime, time, timedelta
from bot2_data_fallback import fallback, stamp
from bot2_data_schedule_gate import SLOTS, NY

MINUTE=timedelta(minutes=1)
GRACE_CANDIDATES=(3,5,10,15)


def candidate_gate(event, repo, now, grace_minutes=3):
    """Only change the grace rejection, never trust, slot or stale rules.

    Call the exact existing fallback first. The combined grace/early-upstream
    rejection permits a shorter grace only after independently checking both.
    Attempt policy, marker proof, frozen provenance and concurrency are still
    mandatory separately. This module is not a workflow entry point.
    """
    if type(grace_minutes) is not int or grace_minutes not in GRACE_CANDIDATES:
        raise ValueError('Unregistered grace candidate')
    original=fallback(event,repo,now)
    if original.get('ready') or original['reason']!='primary_grace_or_early_upstream':
        return original
    local=now.astimezone(NY)
    slot=original['slot']
    due=datetime.combine(local.date(),time(*SLOTS[slot]),NY)
    run=event['workflow_run']
    if local<due+grace_minutes*MINUTE or stamp(run['updated_at'])<due:
        return original
    return dict(ready=True,reason='overdue_primary_fallback',
                session=local.date().isoformat(),slot=slot,due=due.isoformat(),
                delay_minutes=int((local-due)//MINUTE),upstream_run_id=run['id'])


def matched_window(opened, closed, capture):
    """Project the current collector's mature 5-minute cutoff, not coverage."""
    if any(not isinstance(t,datetime) or t.utcoffset() is None
           for t in (opened,closed,capture)):
        raise ValueError('Aware timestamps required')
    opened,closed,capture=(t.astimezone(NY) for t in (opened,closed,capture))
    if not opened<closed or opened.date()!=closed.date() or capture.date()!=opened.date():
        raise ValueError('Same verified session required')
    completed=min(capture-20*MINUTE,closed)
    bins=(completed-opened)//(5*MINUTE)
    minutes=bins*5 if bins>=5 else 0
    return dict(mature_minutes=minutes,through=(opened+minutes*MINUTE-MINUTE).isoformat()
                if minutes else None)


def project(opened,closed,due,gate_at,gate_to_capture,gate_to_upload):
    """Conditional timing only; early trigger eligibility must be verified.

    Do not infer equal coverage, outcome, or historical live quote receipt.
    Compare with a primary capture starting at the nominal slot, and expose
    the loss versus the later actual artifact in the caller's report.
    """
    if any(t.utcoffset() is None for t in (opened,closed,due,gate_at)):
        raise ValueError('Aware timestamps required')
    if not (opened<=due<=gate_at and timedelta(0)<=gate_to_capture<=gate_to_upload):
        raise ValueError('Invalid timeline')
    capture=gate_at+gate_to_capture
    baseline=matched_window(opened,closed,due)
    result=matched_window(opened,closed,capture)
    return dict(gate_at=gate_at.isoformat(),capture_at=capture.isoformat(),
                upload_at=(gate_at+gate_to_upload).isoformat(),
                nominal_slot_mature_minutes=baseline['mature_minutes'],
                meets_nominal_maturity=result['mature_minutes']>=baseline['mature_minutes'],
                **result)
