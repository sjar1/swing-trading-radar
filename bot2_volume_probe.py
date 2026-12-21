"""Exploratory volume persistence only. No price or return labels."""
from statistics import mean
from collections import Counter
import json
import sys


def probe(snapshot):
    dates = snapshot['prior']
    if dates != sorted(set(dates)) or len(dates)!=14:
        raise ValueError('Need 14 chronological sessions')
    days = {}
    for i in range(7,14):
        counts = Counter()
        for rows in snapshot['volumes'].values():
            for j in range(4,68):
                ratios = []
                for k in (j-1,j,j+1):
                    prior = [r[k] for r in rows[i-7:i]]
                    ratios.append(rows[i][k]/mean(prior) if all(prior) and rows[i][k] else None)
                old, current, future = ratios
                if not old or not current or current<1.25:
                    continue
                key = 'sustained' if old>=1.25 else 'fresh'
                if future is None:
                    counts[key+'_missing']+=1
                    continue
                counts[key]+=1
                counts[key+'_persist']+=int(future>=1.25)
                bucket = 'low' if current<1.5 else 'moderate' if current<2 else 'high'
                counts[key+bucket]+=1
                counts[key+bucket+'_persist']+=int(future>=1.25)
        days[dates[i][:10]]=counts
    return days


if __name__=='__main__':
    with open(sys.argv[1]) as file:
        days=probe(json.load(file))
    print(days)
    print(sum(days.values(),Counter()))
