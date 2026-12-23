"""Offline evidence audit for the isolated Bot 2 collector schedule.

Manual/push captures are useful evidence, never proof of scheduled invocation.
Only use an explicit verified session date and a complete workflow run listing.
No network, order, credentials, workflow modification or market inference.
"""
import argparse
import json
from datetime import datetime, timedelta, time
from bot2_data_schedule_gate import SLOTS as EXACT_SLOTS
from bot2_data_fallback import valid_result, GRACE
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
    """Legacy wall-clock audit for reports before the exact-cron gate."""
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
                interpretation='Legacy wall-clock metadata audit only; not valid for the revised exact-cron gate. Validate contents and zero orders separately')


def exact_audit(window,runs,artifacts,reports,as_of,listing_complete=False):
    """Review the revised gate from verified aggregate artifacts, not creation-hour guesses.

    reports is a mapping of GitHub run IDs to downloaded summary objects.
    The caller supplies artifact metadata for those exact runs. A successful
    job without a verified summary cannot establish which cron was accepted.
    No delayed replay is misrepresented as an on-time observation.
    """
    if as_of.utcoffset() is None or type(listing_complete) is not bool:
        raise ValueError('Explicit aware audit clock and listing completeness required')
    opened,closed=map(stamp,(window['open'],window['close']))
    day=opened.astimezone(NY).date()
    if (day.isoformat()!=window['date'] or closed.astimezone(NY).date()!=day
            or not opened<closed or day.weekday()>4):
        raise ValueError('Verified equity session required')
    slots={name:datetime.combine(day,time(h,m),NY) for name,(h,m) in EXACT_SLOTS.items()}
    budget_end=datetime.combine(day,time(20),NY)
    selected={}
    for r in runs:
        if r.get('workflow_id')!=WORKFLOW or r.get('head_branch')!='main':
            continue
        created=stamp(r['created_at'])
        if created.astimezone(NY).date()!=day or created>as_of:continue
        rid=r['id']
        if rid in selected and selected[rid]!=r:raise ValueError('Conflicting run metadata')
        selected[rid]=r
    by_run={}
    for a in artifacts:
        rid=a.get('workflow_run',{}).get('id')
        if rid not in selected or a.get('expired') or a.get('name')!=f'bot2-data-quality-{day.isoformat()}-{rid}':
            continue
        if stamp(a['created_at'])>as_of:continue
        if rid in by_run and by_run[rid]!=a:raise ValueError('Ambiguous artifact metadata')
        by_run[rid]=a
    known={}
    for rid,summary in reports.items():
        rid=int(rid)
        if rid in known and known[rid]!=summary:raise ValueError('Conflicting report for run')
        known[rid]=summary
    verified={name:[] for name in slots}
    fallback={name:[] for name in slots}
    unidentified=[];unidentified_fallback=[]
    for rid,r in selected.items():
        event=r.get('event')
        if event not in ('schedule','workflow_run'):
            continue
        a=by_run.get(rid);report=known.get(rid)
        if a is None or report is None or r['status']!='completed' or r.get('conclusion')!='success':
            (unidentified if event=='schedule' else unidentified_fallback).append(
                dict(run_id=rid,status=r['status'],conclusion=r.get('conclusion'),
                     artifact_id=a['id'] if a else None,report_available=report is not None))
            continue
        if (report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0 or
                report['raw_retention']!='temporary_runner_only' or report['session']!=day.isoformat()
                or report.get('collection_trigger')!=event):
            raise ValueError('Unexpected scheduled/fallback report identity')
        gate=report.get('schedule_gate' if event=='schedule' else 'fallback_gate')
        reason='same_day_due' if event=='schedule' else 'overdue_primary_fallback'
        if not isinstance(gate,dict) or gate.get('ready') is not True or gate.get('reason')!=reason:
            raise ValueError('Missing exact accepted schedule/fallback gate')
        slot=gate.get('slot')
        if slot not in slots or gate.get('session')!=day.isoformat() or stamp(gate['due'])!=slots[slot]:
            raise ValueError('Invalid slot identity')
        delay=gate.get('delay_minutes')
        if type(delay) is not int or delay<0:
            raise ValueError('Invalid gate delay')
        if event=='workflow_run' and (delay<GRACE.total_seconds()/60 or type(gate.get('upstream_run_id')) is not int):
            raise ValueError('Invalid fallback trigger evidence')
        due=slots[slot];earliest=due+timedelta(minutes=delay)
        created=stamp(r['created_at']);captured=stamp(report['captured_at'])
        if (not due<=created<=captured<=stamp(a['created_at'])
                or not earliest<=captured or created>=earliest+timedelta(minutes=1)
                or earliest>=budget_end or captured.astimezone(NY).date()!=day):
            raise ValueError('Inconsistent accepted gate/capture chronology')
        completed=min(captured-timedelta(minutes=20),closed)
        bins=int((completed-opened)/timedelta(minutes=5))
        cutoff=opened+timedelta(minutes=bins*5-1) if bins>=5 else None
        expected_status=('waiting_for_matched_feed' if cutoff is None else
                         'closed' if cutoff==closed-timedelta(minutes=1) else 'partial')
        if report['status']!=expected_status or (report['through'] is None)!=(cutoff is None):
            raise ValueError('Invalid matched capture status')
        if cutoff is not None and stamp(report['through'])!=cutoff:
            raise ValueError('Invalid matched cutoff')
        if cutoff is None and report['feeds']:
            raise ValueError('Unexpected feeds before matched cutoff')
        if set(report['feeds'])-{'iex','sip'}:
            raise ValueError('Unexpected feed')
        feeds={f:report['feeds'].get(f,{}).get('status','unavailable') for f in ('iex','sip')}
        if any(v not in ('ok','unavailable') for v in feeds.values()):
            raise ValueError('Invalid feed status')
        result=dict(run_id=rid,artifact_id=a['id'],delay_minutes=delay,
             captured_at=captured.isoformat(),capture_status=expected_status,
             through=report['through'],feeds=feeds,
             both_feeds_ok=cutoff is not None and all(v=='ok' for v in feeds.values()))
        if event=='workflow_run':
            result.update(upstream_run_id=gate['upstream_run_id'],usable_capture=valid_result(report,day.isoformat(),slot))
            fallback[slot].append(result)
        else:
            verified[slot].append(result)
    rows=[]
    for slot,due in slots.items():
        captures=sorted(verified[slot],key=lambda a:a['run_id'])
        if as_of<due:
            if captures:raise ValueError('Verified artifact before due')
            status='future'
        elif captures:
            status='verified_multiple_artifacts' if len(captures)>1 else 'verified_scheduled_artifact'
        elif as_of<budget_end:
            status='awaiting_verified_artifact'
        else:
            status='not_observed_verified_artifact' if listing_complete else 'listing_incomplete'
        rows.append(dict(slot=slot,due=due.isoformat(),utc=due.astimezone(UTC).isoformat(),
                         status=status,captures=captures,
                         fallback_captures=sorted(fallback[slot],key=lambda a:a['run_id'])))
    return dict(session=day.isoformat(),as_of=as_of.isoformat(),slots=rows,
                unidentified_scheduled_runs=sorted(unidentified,key=lambda r:r['run_id']),
                unidentified_fallback_runs=sorted(unidentified_fallback,key=lambda r:r['run_id']),
                manual_runs=sorted(rid for rid,r in selected.items() if r.get('event')=='workflow_dispatch'),
                push_runs=sorted(rid for rid,r in selected.items() if r.get('event')=='push'),
                listing_complete=listing_complete,
                interpretation='Verified artifact slot identity, actual delayed cutoff and available feeds. No creation-hour guess or on-time assumption. No trading evidence.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('snapshot',type=Path);p.add_argument('runs',type=Path)
    p.add_argument('artifacts',type=Path);p.add_argument('as_of')
    p.add_argument('--complete-listing',action='store_true')
    p.add_argument('--verified-reports',type=Path,help='JSON mapping of run IDs to downloaded aggregate reports')
    p.add_argument('--legacy-wall-clock',action='store_true',help='Old gate only')
    args=p.parse_args()
    load=lambda path:json.loads(path.read_text())
    window=load(args.snapshot)['window'];runs=load(args.runs)['workflow_runs']
    artifacts=load(args.artifacts)['artifacts'];now=stamp(args.as_of)
    if args.legacy_wall_clock:
        if args.verified_reports:p.error('Legacy and exact report modes are separate')
        out=audit(window,runs,artifacts,now,args.complete_listing)
    else:
        out=exact_audit(window,runs,artifacts,load(args.verified_reports) if args.verified_reports else {},
                        now,args.complete_listing)
    print(json.dumps(out,indent=2))
