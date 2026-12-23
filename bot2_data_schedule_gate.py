"""Pure late-start gate for the isolated read-only Bot 2 collector.

Each UTC cron occurrence is identified independently; DST counterpart is
rejected. Allow a delayed start later the same New York session day, until
20:00 local, without changing the intended observation time or inferring
historical receipt. Pre-open snapshots remain independently mandatory.
"""
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
import argparse

NY=ZoneInfo('America/New_York')
SLOTS={'morning':(10,27),'midday':(13,27),'close':(16,35)}
CRONS={'27 14 * * 1-5':'morning','27 15 * * 1-5':'morning',
       '27 17 * * 1-5':'midday','27 18 * * 1-5':'midday',
       '35 20 * * 1-5':'close','35 21 * * 1-5':'close'}


def decide(cron,created,now):
    if any(not isinstance(t,datetime) or t.utcoffset() is None for t in (created,now)):
        raise ValueError('Require aware timestamps')
    local=now.astimezone(NY);made=created.astimezone(NY)
    if cron not in CRONS:return dict(ready=False,reason='unknown_schedule')
    if made.date()!=local.date() or made>local or local.weekday()>4:
        return dict(ready=False,reason='not_same_weekday')
    slot=CRONS[cron];h,m=SLOTS[slot]
    due=datetime.combine(local.date(),time(h,m),NY)
    actual=due.astimezone(timezone.utc)
    minute,hour=map(int,cron.split()[:2])
    if (actual.minute,actual.hour)!=(minute,hour):
        return dict(ready=False,reason='dst_counterpart',slot=slot)
    if made<due or local<due:
        return dict(ready=False,reason='before_due',slot=slot)
    if local.time()>=time(20):
        return dict(ready=False,reason='after_same_day_budget',slot=slot)
    return dict(ready=True,reason='same_day_due',slot=slot,session=local.date().isoformat(),
                due=due.isoformat(),delay_minutes=int((local-due).total_seconds()//60))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cron',required=True);p.add_argument('--created',required=True)
    a=p.parse_args()
    import json
    r=decide(a.cron,datetime.fromisoformat(a.created),datetime.now(timezone.utc))
    print(json.dumps(r))
