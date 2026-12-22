"""Audit closed Bot 2 expanded reports. Read-only, no account interface."""
import json
import sys
from collections import Counter
from pathlib import Path

COSTS = (0, 1, 2, 3, 5)
BASE = ('reference', 'spread', 'trail', 'retry', 'spread_trail',
        'spread_retry', 'trail_retry', 'combined')
VARIANTS = frozenset(BASE + tuple(f'{pattern}_{name}' for pattern in
    ('trend_break', 'mixed_reclaim') for name in BASE))


def audit(report):
    if (report.get('mode') != 'PAPER_DRY_RUN' or report.get('orders_submitted') != 0
            or report.get('status') != 'closed'):
        raise ValueError('Expected closed zero-order dry run')
    if set(report.get('variants', {})) != VARIANTS:
        raise ValueError('Expected all 24 expanded variants')
    session = report['session']
    if report['through'][:10] != session:
        raise ValueError('Session mismatch')
    output = {}
    for name, book in report['variants'].items():
        trades = []
        for trade in book['closed']:
            if trade['decision'][:10] != session or trade['exit_minute'][:10] != session:
                raise ValueError('Trade outside session')
            if type(trade["qty"]) is not int or trade["qty"] <= 0:
                raise ValueError("Invalid quantity")
            trades.append((trade['symbol'], round(100 * trade['net']), trade['qty']))
        grid = {str(cost): sum(net - cost * qty for _, net, qty in trades)
                for cost in COSTS}
        if (grid != book['cost_grid_cents'] or len(trades) != book['completed']
                or grid['0'] != book['net_cents'] or grid['2'] != book['stress_cents']):
            raise ValueError('Variant reconciliation failed')
        unknown = book.get('counts', {}).get('unknown', 0)
        output[name] = dict(trades=trades, unknown=unknown,
                            no_fill=book.get('counts', {}).get('no_fill', 0), grid=grid)
    return output


def summarize(reports):
    sessions = {}
    coverage = {}
    audited = {}
    identity = None
    for report in reports:
        session = report['session']
        current = audit(report)
        key = (report.get('feed'), report.get('policy','original'))
        if identity is not None and key != identity:
            raise ValueError('Separate feeds and policies required')
        identity = key
        details = dict(available=report.get('available'), events=report.get('events'),
                       skipped=report.get('skipped', {}), through=report['through'],
                       bridge_status=report.get('bridge', {}).get('status'),
                       bridge_through=report.get('bridge', {}).get('through'))
        if session in audited:
            if audited[session] != current or coverage[session] != details:
                raise ValueError('Conflicting session reports')
            continue
        audited[session] = current
        coverage[session] = details
    for name in sorted(VARIANTS):
        trades = []
        unknown = no_fill = 0
        for day, report in audited.items():
            book = report[name]
            unknown += book['unknown']
            no_fill += book['no_fill']
            trades.extend((day, *trade) for trade in book['trades'])
        grid = {str(cost): sum(net - cost * qty for _, _, net, qty in trades)
                for cost in COSTS}
        by_symbol = Counter()
        by_day = Counter()
        for day, symbol, net, qty in trades:
            stressed = net - 2 * qty
            by_symbol[symbol] += stressed
            by_day[day] += stressed
        best_symbol = max(by_symbol, key=by_symbol.get, default=None)
        best_day = max(by_day, key=by_day.get, default=None)
        sessions[name] = dict(completed=len(trades), unknown=unknown, no_fill=no_fill,
            grid=grid, best_symbol=best_symbol, best_day=best_day,
            stress_without_best_symbol=(grid['2'] - by_symbol[best_symbol]
                                        if best_symbol else None),
            stress_without_best_day=(grid['2'] - by_day[best_day] if best_day else None))
    reference = sessions['reference']['grid']
    for name, row in sessions.items():
        row['incremental'] = {key: value - reference[key] for key, value in row['grid'].items()}
        symbols, days = Counter(), Counter()
        for day, report in audited.items():
            for variant, direction in ((name, 1), ('reference', -1)):
                for symbol, net, qty in report[variant]['trades']:
                    symbols[symbol] += direction * (net - 2 * qty)
                    days[day] += direction * (net - 2 * qty)
        best_s = max(sorted(symbols), key=symbols.get, default=None)
        best_d = max(sorted(days), key=days.get, default=None)
        row.update(incremental_best_symbol=best_s, incremental_best_day=best_d,
                   incremental_without_best_symbol=row['incremental']['2']-symbols[best_s] if best_s else None,
                   incremental_without_best_day=row['incremental']['2']-days[best_d] if best_d else None)
    return dict(closed_sessions=len(audited), identity=identity, coverage=coverage, variants=sessions)


def render(result):
    print('Closed sessions', result['closed_sessions'])
    print('| Variant | Trades | Missing | Net | +1c | +2c | +3c | +5c | +2c vs ref |')
    print('|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for name, row in result['variants'].items():
        values = [row['grid'][str(i)] / 100 for i in COSTS]
        print('|', name, '|', row['completed'], '|', row['unknown'], '|',
              ' | '.join(f'{value:.2f}' for value in values), '|',
              f"{row['incremental']['2']/100:.2f}", '|')


if __name__ == '__main__':
    result = summarize(json.loads(Path(path).read_text()) for path in sys.argv[1:])
    render(result)
