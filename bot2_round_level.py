"""Offline proxy for selling above whole dollars. All outputs in cents."""
import json
import sys
import bot2_spread_study as study


def clear_path(row):
    entry = round(row['entry'] * 100)
    level = (entry // 100 + 1) * 100 + 1
    return round(row['target'] * 100) < level


def compare(days):
    base, counts = study.replay(days, lambda row: True)
    kept, filtered = study.replay(days, clear_path)
    delta = kept + [(d, s, -n, -q) for d, s, n, q in base]
    return dict(sessions=len(days), baseline=study.metrics(base), screened=study.metrics(kept),
                completed=[len(base),len(kept)], unknown=[counts['unknown'],filtered['unknown']],
                incremental=study.metrics(delta))


if __name__ == '__main__':
    data = study.read_days(sys.argv[1:])
    for start,end in [('2026-09-17','2026-12-16'),('2026-12-17','2026-12-17'),('2026-12-18','9999-12-31')]:
        sample = {k:v for k,v in data.items() if start <= k <= end}
        if sample:
            print(start, json.dumps(compare(sample)))
