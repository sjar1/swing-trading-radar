"""Report fixed-config sensitivity without imputing missing observations."""
import json,sys
import bot2_calendar_review as calendar
import bot2_rotation as r


def evaluate(days):
    cov=calendar.coverage(days)
    if cov['unexpected']:
        raise ValueError('Unexpected dates')
    regular=calendar.regular()+['2026-12-%02d'%i for i in r.s.f.CHECK]
    prior={d:days[d] for d in regular if d<=r.s.CUT and d in days}
    later={d:days[d] for d in regular if d>r.s.CUT and d in days}
    if (len(prior),len(later))!=((170,62) if cov['missing'] else (177,63)):
        raise ValueError('Unexpected split')
    if cov['missing'] and cov['missing']!=['2026-'+k for k in
            ('03-30','03-31','04-30','06-30','07-30','07-31','08-31','09-30')]:
        raise ValueError('Unknown calendar gaps')
    cohort=r.qc.freeze(prior)
    scores=[r.run(prior,k,cohort)[0] for k in r.GRID]
    from bot2_monthly_review import winner
    chosen=winner(scores)
    # Exclude the final two regular sessions of every completed month.
    ends={d for month in range(1,12) for d in
          [k for k in regular if k.startswith('2026-%02d-'%month)][-2:]}
    return dict(coverage=cov,prior_sessions=len(prior),chosen=chosen,
                available=r.compare(later,chosen['config'],cohort),
                excluding_month_ends=r.compare({k:v for k,v in later.items() if k not in ends},
                                              chosen['config'],cohort))


if __name__=='__main__':
    print(json.dumps(evaluate(r.s.read_days(sys.argv[1:]))))
