"""One-shot Jan4 GitHub Actions gate; no network/credentials.
Wrapper supplies authenticated API metadata. Earliest eligible run wins even
if it failed; a later scheduled/manual run must never retry it.
"""
from bot2_crossfeed_asof import _dt
from datetime import datetime,timezone
import re
REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
WORKFLOW='.github/workflows/bot2-native-target-jan04.yml'
UPSTREAM='.github/workflows/bot2-expanded.yml'
UPSTREAM_ID=462557323
UPSTREAM_BLOB='42827fe4852bb78f3c6b70f9c0c103af93a284b1'
UPSTREAM_PIN='1defdc2589c14bd909666708cfe44958ab58c50e'
UPSTREAM_HISTORY_BLOB='bf602257fbe21310524a3d633a1c60ea7a25c7e5'
DAY='2027-01-04'
NAME='bot2-frozen-2027-01-04-be1c39be6b8fdf8495960f451c74cd8d1a407e98'
MARKER='bot2-native-target-jan04-attempt'
SCHEDULE_FIRST=_dt(DAY+'T14:52:00Z')
MANUAL_FIRST=_dt(DAY+'T15:04:00Z')
MANUAL_LAST=_dt(DAY+'T15:10:00Z')
LAST_CREATED=_dt(DAY+'T15:12:00Z')
LAST_START=_dt(DAY+'T15:15:55Z')
OPEN=_dt(DAY+'T14:30:00Z')
HEX=re.compile(r'^[a-f0-9]{40}$')


def eligible(r):
    if (r.get('actor',{}).get('login')!='sjar1' or
        r.get('head_repository',{}).get('full_name')!=REPO or
        r.get('path')!=WORKFLOW or type(r.get('id')) is not int):
        return False
    t=_dt(r['created_at'])
    return ((r.get('event')=='schedule' and r.get('head_branch')=='main' and SCHEDULE_FIRST<=t<LAST_CREATED)
        or (r.get('event')=='workflow_dispatch' and r.get('head_branch')==BRANCH and MANUAL_FIRST<=t<MANUAL_LAST))


def launch(runs,run_id,attempt,now,markers):
    if not SCHEDULE_FIRST<=_dt(now)<LAST_START:return 'outside_launch_window'
    if type(run_id) is not int or attempt!=1:return 'wrong_attempt'
    items=runs.get('workflow_runs')
    if (not isinstance(items,list) or len(items)>100 or runs.get('total_count')!=len(items)
        or len({r['id'] for r in items})!=len(items)):
        raise ValueError('incomplete workflow run list')
    valid=[r for r in items if eligible(r)]
    if not valid:return 'not_eligible'
    first=min(valid,key=lambda r:(_dt(r['created_at']),r['id']))
    if first['id']!=run_id:return 'earlier_launch_exists'
    if first.get('run_attempt')!=1:return 'wrong_attempt'
    rows=markers.get('artifacts')
    if (not isinstance(rows,list) or len(rows)>100 or markers.get('total_count')!=len(rows)
        or any(a.get('name')!=MARKER for a in rows)):
        raise ValueError('incomplete attempt marker list')
    if rows:return 'attempt_already_marked'
    return 'eligible_once'


def choose_artifact(listing):
    rows=listing.get('artifacts')
    if (not isinstance(rows,list) or len(rows)>100 or listing.get('total_count')!=len(rows)
        or any(a.get('name')!=NAME for a in rows)):
        raise ValueError('incomplete frozen artifact listing')
    valid=[a for a in rows if a.get('expired') is False and
           a.get('workflow_run',{}).get('head_branch')=='main' and _dt(a['created_at'])<OPEN]
    if len(valid)!=1:raise ValueError('require exactly one pre-open artifact')
    a=valid[0]
    if (type(a.get('id')) is not int or a['id']<=0 or
        not re.fullmatch(r'sha256:[0-9a-f]{64}',a.get('digest','')) or
        type(a.get('size_in_bytes')) is not int or not 0<a['size_in_bytes']<=8*1024*1024 or
        _dt(a['created_at'])<_dt(DAY+'T00:00:00Z')):
        raise ValueError('invalid artifact metadata')
    return a


def upstream(a,run,wf_meta,history_meta):
    w=a['workflow_run'];head=w.get('head_sha')
    if (not isinstance(head,str) or not HEX.fullmatch(head) or
        w.get('id')!=run.get('id') or run.get('head_sha')!=head or run.get('head_branch')!='main'
        or run.get('path')!=UPSTREAM or run.get('workflow_id')!=UPSTREAM_ID
        or run.get('head_repository',{}).get('full_name')!=REPO or run.get('actor',{}).get('login')!='sjar1'
        or run.get('run_attempt')!=1 or run.get('status')!='completed' or run.get('conclusion')!='success'
        or not _dt(run['created_at'])<=_dt(a['created_at'])<OPEN
        or wf_meta.get('sha')!=UPSTREAM_BLOB or history_meta.get('sha')!=UPSTREAM_HISTORY_BLOB):
        raise ValueError('untrusted upstream or changed fixed source')
    return True
