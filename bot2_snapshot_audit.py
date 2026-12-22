"""Offline repeatability and matched benchmark coverage for Bot 2 snapshots.

No networking or strategy decisions. Shared aggregate blocks are compared,
not summed as independent samples; endpoint coverage is not strategy evidence.
"""
import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from bot2_volume_reconcile import reconcile

PROXIES = {'SPY': 16, 'QQQ': 2, 'IWM': 2, 'DIA': 2}
FEEDS = ('iex', 'sip')


def timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError('Timezone required')
    return stamp


def matched(report):
    pair = report.get('source_quality', {}).get('paired', {})
    if pair.get('status') != 'ok' or 'through' not in pair.get('data', {}):
        return None
    data = pair['data']
    stamp = timestamp(data['through'])
    if stamp.date().isoformat() != report['session'] or stamp > timestamp(report['through']):
        raise ValueError('Invalid matched cutoff')
    size = data['symbols']
    if type(size) is not int or size <= 0 or size != report['available']:
        raise ValueError('Invalid matched population')
    results = {}
    for feed in FEEDS:
        entry = data.get(feed, {})
        if entry.get('status') != 'ok':
            results[feed] = None
            continue
        d = entry['data']
        gaps = d['proxy_missing']
        if (set(gaps) != set(PROXIES) or any(type(n) is not int or not 0 <= n <= PROXIES[s]
                                             for s, n in gaps.items())
                or type(d['proxy_complete']) is not bool
                or d['proxy_complete'] != (not any(gaps.values()))):
            raise ValueError('Invalid benchmark endpoint counts')
        for key in ('fresh', 'full5', 'full22', 'peer_pairs'):
            if type(d[key]) is not int or not 0 <= d[key] <= size:
                raise ValueError('Invalid minute coverage')
        if not d['full22'] <= d['full5'] <= d['fresh'] or d['peer_pairs'] > d['fresh']:
            raise ValueError('Inconsistent minute coverage')
        results[feed] = dict(d, coverage_only_without_dia=not any(
            n for s, n in gaps.items() if s != 'DIA'))
    return stamp, size, results


def summarize(reports):
    sequence = sorted(reports, key=lambda r: timestamp(r['through']))
    if not sequence:
        raise ValueError('At least one report required')
    first = sequence[0]
    identity = tuple(first[k] for k in ('session', 'feed', 'frozen_at', 'prior', 'watch'))
    previous = None
    changes = []
    volumes = []
    observations = {}
    for r in sequence:
        if tuple(r[k] for k in ('session', 'feed', 'frozen_at', 'prior', 'watch')) != identity:
            raise ValueError('Separate sessions and frozen watchlists required')
        volumes.append(reconcile(r))
        if previous is not None:
            a, b = (p['volume_probe']['blocks'] for p in (previous, r))
            overlap = set(a) & set(b)
            changes.append(dict(from_through=previous['through'], to_through=r['through'],
                                shared=len(overlap), identical=sum(a[t] == b[t] for t in overlap),
                                changed=sorted(t for t in overlap if a[t] != b[t]),
                                disappeared=sorted(set(a)-set(b)), added=len(set(b)-set(a))))
        previous = r
        pair = matched(r)
        if pair:
            stamp, size, results = pair
            # Same cutoff is one observation, not another independent window.
            if stamp in observations and observations[stamp] != (size, results):
                raise ValueError('Conflicting matched observations at identical cutoff')
            observations[stamp] = (size, results)
    coverage = {}
    for feed in FEEDS:
        rows = [d[feed] for _, d in observations.values() if d[feed] is not None]
        coverage[feed] = dict(available_windows=len(rows), unavailable_windows=len(observations)-len(rows),
            all_proxy_complete=sum(r['proxy_complete'] for r in rows),
            coverage_only_without_dia=sum(r['coverage_only_without_dia'] for r in rows),
            proxy_missing_windows={s: sum(r['proxy_missing'][s] > 0 for r in rows) for s in PROXIES},
            proxy_missing_endpoints={s: sum(r['proxy_missing'][s] for r in rows) for s in PROXIES})
    return dict(session=first['session'], snapshots=len(sequence), latest=volumes[-1],
                overlaps=changes, matched_windows=len(observations), benchmark_coverage=coverage,
                interpretation='Shared aggregate counts, not raw-price equality or independent sessions')


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('reports', nargs='+', type=Path)
    args = cli.parse_args()
    print(json.dumps(summarize([json.loads(p.read_text()) for p in args.reports]), indent=2))
