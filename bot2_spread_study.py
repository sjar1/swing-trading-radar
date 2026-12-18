"""Offline only. python bot2_spread_study.py historical.zip december.zip [forward.zip]

Supply Bot 2 dry-run archives or extracted JSON. All money in cents.
Frozen research split from Dec 17. Dec 17 is a bridge day because the
hypothesis was recorded after close. Forward evidence starts Dec 18.
"""
import json
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

import bot2_forward as f

CUT = '2026-09-16'
FROZEN = frozenset(('AI', 'CLSK', 'MARA', 'WULF'))


def read_days(paths):
    days = {}
    for path in paths:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as archive:
                data = json.loads(archive.read('bot2_forward.json'))
        else:
            data = json.loads(Path(path).read_text())
        if data['mode'] != 'PAPER_DRY_RUN' or data['orders_submitted'] != 0:
            raise ValueError('Expected zero-order PAPER dry run')
        for key, day in data['days'].items():
            if not key.endswith(' SIP') or day['status'] != 'closed':
                continue
            stamp = date.fromisoformat(day["through"][:10]).isoformat()
            if key[:-4] not in (stamp, str(int(stamp[-2:]))):
                raise ValueError('Wrong session date ' + key)
            if days.setdefault(stamp, day) != day:
                raise ValueError('Conflicting snapshots ' + key)
    return dict(sorted(days.items()))


def penny(row):
    return round(row['ask'] - row['bid'], 6) == .01


def select(days, strict=False):
    quotes = defaultdict(list)
    for stamp, day in days.items():
        if stamp > CUT:
            continue
        for row in day['rows'] + day['trials']:
            if row['signal'] != 'qualified':
                continue
            if strict and row.get('trial') not in (None, *f.PATTERNS):
                continue
            quotes[row['symbol']].append(penny(row))
    return {s for s, q in quotes.items() if len(q) >= 5 and 10*sum(q) >= 9*len(q)}


def replay(days, keep):
    counts = Counter()
    trades = []
    for stamp, day in days.items():
        pool = {k: [x for x in day[k] if x['signal'] == 'qualified' and keep(x)]
                for k in ('rows', 'trials')}
        ledger = f.portfolio(pool, f.PATTERNS)
        counts.update(ledger['counts'])
        trades.extend((stamp, x['symbol'], round(x['net']*100), x['qty'])
                      for x in ledger['closed'])
    return trades, counts


def metrics(trades):
    result = {'net': sum(t[2] for t in trades)}
    result['stress'] = sum(n-2*q for _, _, n, q in trades)
    for i, label in enumerate(('day', 'symbol')):
        amounts = Counter()
        for t in trades:
            amounts[t[i]] += t[2]-2*t[3]
        best = max(amounts, key=amounts.get, default=None)
        result['best_'+label] = best
        result['without_'+label] = result['stress']-amounts[best] if best else None
    return result


def compare(days, frozen=FROZEN):
    screens = dict(base=lambda x: True,
                   current=lambda x: round(x['ask']-x['bid'], 6) <= .01,
                   historical=lambda x: x['symbol'] in frozen)
    screens['both'] = lambda x: screens['historical'](x) and screens['current'](x)
    output = {}
    for name, keep in screens.items():
        trades, counts = replay(days, keep)
        if name == 'base':
            inverse = [(d, s, -n, -q) for d, s, n, q in trades]
        output[name] = dict(completed=len(trades), unknown=counts['unknown'],
                            no_fill=counts['no_fill'], **metrics(trades),
                            delta=metrics(trades+inverse))
    return output


def report(days):
    out = {}
    train = [d for d in days if d <= CUT]
    if train:
        if len(train) != 170 or max(train) != CUT or select(days) != FROZEN:
            raise ValueError('Selection archive does not reproduce frozen cohort')
        out['eligible_patterns_only'] = sorted(select(days, True))
    for label, start, end in [('replay','2026-09-17','2026-12-16'),
                              ('bridge','2026-12-17','2026-12-17'),
                              ('forward','2026-12-18','9999-12-31')]:
        sample = {k:v for k,v in days.items() if start <= k <= end}
        if sample:
            out[label] = dict(sessions=len(sample), through=max(sample), **compare(sample))
            if train and select(days, True) != FROZEN:
                out[label]['eligible_only'] = compare(sample, select(days, True))['historical']
    if not any(k in out for k in ('replay','bridge','forward')):
        raise ValueError('No closed evaluation SIP sessions')
    return out


if __name__ == '__main__':
    print(json.dumps(report(read_days(sys.argv[1:])), indent=2))
