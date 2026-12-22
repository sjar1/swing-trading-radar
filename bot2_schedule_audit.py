"""Offline evidence audit for the isolated Bot 2 collector schedule.

Manual/push captures are useful evidence, never proof of scheduled invocation.
Only use an explicit verified session date and a complete workflow run listing.
No network, order, credentials, workflow modification or market inference.
"""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY=ZoneInfo('America/New_York')
UTC=ZoneInfo('UTC')
SLOTS=((10,27),(13,27),(16,35))
WORKFLOW=464002220


def stamp(value):
    t=datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError('Timezone required')
    return t


def audit(window,runs,artifacts,as_of,listing_complete=False):
    if as_of.utcoffset() is None:
        raise ValueError('Timezone required')
    opened,closed=map(stamp,(window['open'],window['close']))
    day=opened.astimezone(NY).date()
    if (day.isoformat()!=window['date'] or closed.astimezone(NY).date()!=day
            or not opened<closed or day.weekday()>4):
        raise ValueError('Verified equity session required')
    if type(listing_complete) is not bool:
        raise ValueError('Listing completeness must be explicit')
    by_run={}
    for a in artifacts:
        if not a.get('expired') and a.get('workflow_run',{}).get('id') is not None:
            run_id=a['workflow_run']['id']
            if a.get('name')==f'bot2-data-quality-{day.isoformat()}-{run_id}':
                by_run.setdefault(run_id,[]).append(a['id'])
    selected={}
    for r in runs:
        if r.get('workflow_id')!=WORKFLOW or r.get('head_branch')!='main':
            continue
        t=stamp(r['created_at']).astimezone(NY)
        if t.date()!=day or t>as_of:
            continue
        if r['id'] in selected and selected[r['id']]!=r:
            raise ValueError('Conflicting run metadata')
        selected[r['id']]=r
    scheduled=[r for r in selected.values() if r.get('event')=='schedule']
    manual=[r['id'] for r in selected.values() if r.get('event')=='workflow_dispatch']
    slots=[]
    used=set()
    for hour,minute in SLOTS:
        expected=datetime(day.year,day.month,day.day,hour,minute,tzinfo=NY)
        gate_end=expected.replace(minute=0)+timedelta(hours=1)
        # The deployed gate checks the runner's wall-clock hour. Creation
        # time is the only available metadata so this is a plausible match,
        # not proof of the underlying cron event or actual gate execution.
        candidates=[r for r in scheduled if expected<=stamp(r['created_at'])<gate_end]
        used.update(r['id'] for r in candidates)
        results=[dict(run_id=r['id'],status=r['status'],conclusion=r.get('conclusion'),
                      artifact_ids=by_run.get(r['id'],[])) for r in candidates]
        if as_of<expected:
            status='future'
        elif not candidates:
            status=('not_observed_listing_incomplete' if not listing_complete else
                    'not_observed_within_gate' if as_of>=gate_end else 'awaiting_within_gate')
        elif any(r['conclusion']=='success' and r['artifact_ids'] for r in results):
            status='scheduled_artifact_present'
        elif any(r['status']!='completed' for r in results):
            status='scheduled_in_progress'
        elif any(r['conclusion']=='success' for r in results):
            status='scheduled_success_no_artifact'
        else:
            status='scheduled_failed_or_skipped'
        slots.append(dict(expected=expected.isoformat(),utc=expected.astimezone(UTC).isoformat(),
                          gate_end=gate_end.isoformat(),status=status,runs=results))
    return dict(session=day.isoformat(),as_of=as_of.isoformat(),slots=slots,
                manual_runs=sorted(manual),push_runs=sorted(r['id'] for r in selected.values() if r.get('event')=='push'),
                unmatched_scheduled_runs=sorted(r['id'] for r in scheduled if r['id'] not in used),
                listing_complete=listing_complete,
                interpretation='Artifact metadata only; validate contents, matched cutoff and zero orders separately')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('runs',type=Path)
    p.add_argument('artifacts',type=Path);p.add_argument('as_of')
    p.add_argument('--complete-listing',action='store_true')
    args=p.parse_args()
    load=lambda path:json.loads(path.read_text())
    print(json.dumps(audit(load(args.snapshot)['window'],load(args.runs)['workflow_runs'],
                          load(args.artifacts)['artifacts'],stamp(args.as_of),args.complete_listing),indent=2))
