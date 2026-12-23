"""Read-only Bot 2 delivery fallback; no trading, network, or credential actions.

Select only an overdue same-day slot from a trusted expanded-research completion.
Serialized collector jobs record bounded attempts independently of the result.
A manual capture is never evidence of schedule or fallback delivery.
"""
import argparse
import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from bot2_data_schedule_gate import NY, SLOTS

GRACE=timedelta(minutes=15)
COOLDOWN=timedelta(minutes=20)
MAX_ATTEMPTS=2
WORKFLOW_ID=462557323
WORKFLOW_PATH='.github/workflows/bot2-expanded.yml'


def stamp(value):
    t=datetime.fromisoformat(value)
    if t.utcoffset() is None:
        raise ValueError('Timezone required')
    return t


def fallback(event, repo, now):
    if now.utcoffset() is None:
        raise ValueError('Timezone required')
    run=event.get('workflow_run',{})
    if (event.get('action')!='completed' or event.get('repository',{}).get('full_name')!=repo
            or run.get('workflow_id')!=WORKFLOW_ID or run.get('path')!=WORKFLOW_PATH
            or run.get('head_branch')!='main' or run.get('head_repository',{}).get('full_name')!=repo
            or run.get('conclusion')!='success' or type(run.get('id')) is not int):
        return dict(ready=False,reason='untrusted_upstream')
    local=now.astimezone(NY)
    done=stamp(run['updated_at'])
    made=stamp(run['created_at'])
    if (local.weekday()>4 or local.time()>=time(20) or done.astimezone(NY).date()!=local.date()
            or made.astimezone(NY).date()!=local.date() or not made<=done<=now
            or now-done>timedelta(minutes=45)):
        return dict(ready=False,reason='stale_or_outside_budget')
    due=[(datetime.combine(local.date(),time(h,m),NY),slot)
         for slot,(h,m) in SLOTS.items() if datetime.combine(local.date(),time(h,m),NY)<=local]
    if not due:
        return dict(ready=False,reason='before_first_slot')
    when,slot=max(due)
    # Do not revive a prior slot while a newer primary slot is in its grace.
    if local<when+GRACE or done<when:
        return dict(ready=False,reason='primary_grace_or_early_upstream',slot=slot)
    return dict(ready=True,reason='overdue_primary_fallback',session=local.date().isoformat(),
                slot=slot,due=when.isoformat(),delay_minutes=int((local-when).total_seconds()//60),
                upstream_run_id=run['id'])


def valid_result(report, session, slot):
    if (report.get('session')!=session or report.get('mode')!='PAPER_DRY_RUN'
            or type(report.get('orders_submitted')) is not int or report['orders_submitted']!=0
            or report.get('raw_retention')!='temporary_runner_only'
            or report.get('status') not in ('partial','closed') or not report.get('through')):
        return False
    trigger=report.get('collection_trigger')
    gate=report.get('schedule_gate' if trigger=='schedule' else 'fallback_gate',{})
    if (trigger not in ('schedule','workflow_run') or gate.get('ready') is not True
            or gate.get('session')!=session or gate.get('slot')!=slot
            or gate.get('reason')!=('same_day_due' if trigger=='schedule' else 'overdue_primary_fallback')):
        return False
    due=stamp(gate['due'])
    expected=datetime.combine(datetime.fromisoformat(session).date(),time(*SLOTS[slot]),NY)
    captured=stamp(report['captured_at'])
    through=stamp(report['through'])
    if due!=expected or not due<=captured or not through<captured or through.astimezone(NY).date().isoformat()!=session:
        return False
    if slot=='close' and report['status']!='closed':
        return False
    for f in ('iex','sip'):
        feed=report.get('feeds',{}).get(f,{})
        q=feed.get('quality',{});valid=q.get('valid_minutes');expected=q.get('expected_minutes')
        if (feed.get('status')!='ok' or type(valid) is not int or type(expected) is not int
                or not 0<valid<=expected):
            return False
    return True


def attempt_policy(attempts,session,slot,now):
    """Only trusted attempt metadata supplied by the serialized workflow.

    Missing result remains a consumed attempt; a second is allowed after
    cooldown but never beyond the cap. Future/ambiguous metadata fails closed.
    """
    if slot not in SLOTS or now.utcoffset() is None or now.astimezone(NY).date().isoformat()!=session:
        raise ValueError('Invalid attempt context')
    seen=set(); times=[]
    for row in attempts:
        rid=row['run_id']
        if type(rid) is not int or rid in seen:
            raise ValueError('Duplicate/invalid attempt')
        seen.add(rid); created=stamp(row['created_at'])
        if created.astimezone(NY).date().isoformat()!=session or created>now:
            raise ValueError('Invalid attempt time')
        times.append(created)
        result=row.get('report')
        if result is not None and valid_result(result,session,slot):
            return dict(ready=False,reason='verified_slot_already_captured',attempts=len(attempts),run_id=rid)
    if len(attempts)>=MAX_ATTEMPTS:
        return dict(ready=False,reason='attempt_budget_exhausted',attempts=len(attempts))
    if times and now-max(times)<COOLDOWN:
        return dict(ready=False,reason='retry_cooldown',attempts=len(attempts))
    return dict(ready=True,reason='bounded_attempt_allowed',attempts=len(attempts))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    gate=sub.add_parser('gate');gate.add_argument('event',type=Path);gate.add_argument('repo')
    policy=sub.add_parser('attempt');policy.add_argument('attempts',type=Path)
    policy.add_argument('session');policy.add_argument('slot',choices=SLOTS)
    a=p.parse_args();now=datetime.now(timezone.utc)
    if a.command=='gate':
        result=fallback(json.loads(a.event.read_text()),a.repo,now)
    else:
        result=attempt_policy(json.loads(a.attempts.read_text()),a.session,a.slot,now)
    print(json.dumps(result,allow_nan=False))
