"""Offline validation for the 2026 Jan-Nov research archive only.
Source https://www.nyse.com/trade/hours-calendars. Early close kept separate.
"""
from datetime import date,datetime,time,timedelta
import os,json,sys
import bot2_spread_study as s

CLOSED={'01-01','01-19','02-16','04-03','05-25','06-19','07-03','09-07','11-26'}
SHORT='2026-11-27'


def regular():
    days=[]
    d=date(2026,1,1)
    while d<=date(2026,11,30):
        if d.weekday()<5 and d.strftime('%m-%d') not in CLOSED and d.isoformat()!=SHORT:
            days.append(d.isoformat())
        d+=timedelta(days=1)
    return days


def coverage(days):
    expected=set(regular())
    actual={d for d in days if '2026-01-01'<=d<='2026-11-30'}
    return dict(expected_regular=len(expected),observed_regular=len(actual&expected),
                missing=sorted(expected-actual),unexpected=sorted(actual-expected-{SHORT}),
                shortened_present=SHORT in actual)


def rebuild(now):
    """Optional full research rebuild via the existing read-only source.
    Start at January 2 to recreate histories in order. Never merge into legacy.
    """
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0' or now.tzinfo is None:
        raise ValueError('Require dry run and aware clock')
    zone=s.f.r.NY
    if now.astimezone(zone).date()<=date(2026,11,30):
        raise ValueError('Incomplete period')
    history=[[0,0.],[0,0.]]
    past=[]
    days={}
    for d in regular():
        start=datetime.combine(date.fromisoformat(d),time(9,30),zone)
        row=s.f.observe(start,now,'sip',history,True,past)
        if row['status']!='closed' or row['through']!=(start+timedelta(minutes=389)).isoformat():
            raise ValueError('Incomplete regular session '+d)
        days[d+' SIP']=row
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,window='2026 Jan-Nov regular sessions only',
                as_of=now.isoformat(),days=days,history=history)


if __name__=='__main__':
    print(json.dumps(coverage(s.read_days(sys.argv[1:]))))
