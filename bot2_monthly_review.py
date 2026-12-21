"""Monthly forward replay of the fixed 36 research variants. Never submit orders."""
import json,sys
import bot2_rotation as r


def schedule(days):
    prior={d:v for d,v in days.items() if d<=r.s.CUT}
    cohort,ranked=r.rank(prior)
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(later)!=62:
        raise ValueError('Incomplete evaluation')
    rows=[]
    reference=[]
    hypothetical=[]
    admitted=[]
    for month in sorted(set(d[:7] for d in later)):
        sample={d:v for d,v in later.items() if d.startswith(month)}
        if max(prior)>=min(sample):
            raise ValueError('Overlapping periods')
        if rows:
            # Quote cohort stays frozen at September 16. Only timing and exit ranking updates.
            ranked=[r.run(prior,k,cohort)[0] for k in r.GRID]
        choice=winner(ranked)
        selected,trades=r.run(sample,choice['config'],cohort)
        control,base=r.run(sample,r.GRID[0],cohort)
        passed=choice['score']>0
        if passed:
            admitted.extend(trades)
        reference.extend(base)
        hypothetical.extend(trades)
        rows.append(dict(month=month,prior_end=max(prior),first=min(sample),last=max(sample),
                         score=choice['score'],passed=passed,diagnostic=selected,control=control))
        prior.update(sample)
    inverse=[(d,k,-v,-n) for d,k,v,n in reference]
    return dict(blocks=rows,qualified_blocks=sum(x['passed'] for x in rows),
                qualified_completions=len(admitted),diagnostic=r.s.metrics(hypothetical),
                delta=r.s.metrics(hypothetical+inverse))


def winner(scores):
    eligible=[v for v in scores if v['completed']>=30]
    if not eligible:
        raise ValueError('No eligible configuration')
    return min(eligible,key=lambda v:(-v['score'],v['config']))


if __name__=='__main__':
    print(json.dumps(schedule(r.s.read_days(sys.argv[1:]))))
