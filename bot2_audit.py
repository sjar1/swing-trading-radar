"""Independently reconcile simulated portfolios before publishing a scan."""
import bot2_timing as timing


def audit(report):
    if report['orders_submitted'] != 0 or report['mode'] != 'PAPER_DRY_RUN':
        raise ValueError('Not a dry run')
    session = report['session']
    study = report['timing']
    closed = report['status']=='closed'
    if report['status'] not in ('closed','partial') or report['through'][:10]!=session:
        raise ValueError('Invalid observation window')
    if any(day>session for day in study['history']) or (session in study['history'])!=closed:
        raise ValueError('Invalid timing history boundary')
    rules = set(timing.RULES)|{'personalized'}
    if (len(report['variants'])!=24 or set(study['portfolios'])!=rules
            or set(study['screens'])!=rules):
        raise ValueError('Missing strategy comparison')
    checked = 0
    def check(book, trades):
        nonlocal checked
        if len(trades)!=book['completed'] or any(type(q)!=int or q<=0 for _,_,q in trades):
            raise ValueError('Trade count or quantity mismatch')
        totals = {str(k):sum(n-k*q for _,n,q in trades) for k in (0,1,2,3,5)}
        if totals!=book['cost_grid_cents']:
            raise ValueError('Cost reconciliation failed')
        checked += 1
        return totals
    for group in (report['variants'],report['lead_trial'],report['persistence']):
        for name,book in group.items():
            if name in ('missing','leaders'):
                continue
            trades = []
            for c in book['closed']:
                if not (c['decision'][:10]==c['exit_minute'][:10]==session
                        and c['decision']<=c['exit_minute']<=report['through']):
                    raise ValueError('Invalid simulated holding period')
                net = round((c['exit_price']-c['entry']-c['cost'])*c['qty'],2)
                if net!=c['net']:
                    raise ValueError('Exit arithmetic mismatch')
                trades.append((c['symbol'],round(100*net),c['qty']))
            if group is not report['variants']:
                book['cost_grid_cents'] = {str(k):book['net_cents']-k*sum(q for _,_,q in trades)
                                           for k in (0,1,2,3,5)}
            totals = check(book,trades)
            if totals['0']!=book['net_cents'] or totals['2']!=book['stress_cents']:
                raise ValueError('Portfolio totals inconsistent')
    for rule,book in study['portfolios'].items():
        check(book,book['trades'])
        screens = study['screens'][rule]
        for key in ('technical','top_pick'):
            check(screens[key],screens[key]['trades'])
    if checked!=72:
        raise ValueError('Incomplete audit')
    return dict(portfolios=checked,cost_checks=checked*5,
                reference_unknown=report['variants']['reference']['counts'].get('unknown',0),
                first_signals=len(study['episodes']),closed=closed)
