"""Isolated timing portfolios. One first spread-qualified episode per stock/day."""
from collections import Counter
from datetime import timedelta
import bot2_expansion as x
import bot2_technicals as tech

M = x.M
DELAYS = (1,3,5,10,15,20,30,45,60)
RULES = ('immediate',)+tuple(str(v) for v in DELAYS)+('pullback','second_break','skip')
MIN_HISTORY = 10


def profile(history, key, day):
    samples = [history[d][key] for d in sorted(history) if d<day and key in history[d]]
    out = dict(observations=len(samples),choice='skip',reason='insufficient history')
    if not samples:
        return out
    for field in ('failed','dip'):
        known = [s[field] for s in samples if s[field] is not None]
        out[field+'_known'] = len(known)
        out[field+'_rate'] = sum(known)/len(known) if known else None
    # Compare on exactly the same days. Missing outcomes cannot count as flat.
    scores = {}
    for rule in RULES[:-1]:
        pairs = [(s['scores'][rule],s['scores']['immediate']) for s in samples]
        if any(a is None or b is None for a,b in pairs):
            continue
        values = [a for a,b in pairs]
        if sum(v!=0 for v in values)<MIN_HISTORY:
            continue
        halves = (values[:len(values)//2],values[len(values)//2:])
        delta = [a-b for a,b in pairs]
        if min(map(sum,halves))<=0 or sum(values)<=max(values):
            continue
        if rule!='immediate' and sum(delta)<=max(delta):
            continue
        scores[rule] = sum(values)
    if scores:
        out.update(choice=max(scores,key=scores.get),reason='prior stressed results')
    elif len(samples)>=MIN_HISTORY:
        out['reason']='no robust timing advantage'
    return out


def label(c):
    if 'net' in c:
        return round(c['net']*100)-2*c['qty']
    if c['outcome'] in ('ask_outside_limit','open_outside_limit','skip','rejected','expired','extended','fading'):
        return 0
    return None


def episode(event, data, indexes, frozen, cutoff, clock, history, quote_reader=None):
    quote_reader = x.r.quote_pair if quote_reader is None else quote_reader
    symbol,t,bars,market,rv,pattern,pre,post = event
    initial = x.candidate(symbol,t,bars,market,rv,pattern,pre,True)
    if not initial:
        return None
    w = frozen['window']
    start,end,flat = map(x.parse,(w['open'],w['entry_end'],w['flatten_start']))
    rows = data[symbol]
    period = 'am' if t.hour<12 else 'pm'
    key = '/'.join([frozen['feed'],symbol,pattern,period])
    p = profile(history,key,w['date'])
    level = max(b['h'] for b in bars[-16:-1]) if pattern=='trend_break' else bars[-1]['c']
    span = initial['entry']-initial['stop']
    due = {'immediate':0,**{str(n):n for n in DELAYS}}
    dip = failed = False
    high = bars[-1]['h']
    elapsed = 0
    gap = False
    for n in range(1,61):
        at = t+n*M
        if at>=end or at-M>cutoff:
            break
        b = rows.get(at-M)
        if not b:
            gap = True
            break
        elapsed = n
        # Only a dip or close below on a previous completed bar can trigger a recovery.
        if dip and b['c']>max(level,rows[at-2*M]['h']):
            due.setdefault('pullback',n)
        if failed and b['c']>high:
            due.setdefault('second_break',n)
        high = max(high,b['h'])
        dip |= b['l']<=bars[-1]['c']-.5*span
        failed |= b['c']<level
    ended = elapsed==60 or cutoff+2*M>=end
    cache = {}
    def evaluate(n):
        at = t+n*M
        if at>=end:
            return dict(outcome='expired')
        if n>elapsed:
            return dict(outcome='missing_bar' if gap else 'waiting')
        if at+timedelta(seconds=2)>clock:
            return dict(outcome='waiting')
        c, update = initial,post
        if n:
            prefix = bars+[rows[t+i*M] for i in range(n)]
            last = prefix[-1]
            context = x.r.decision_context(at-M,symbol,data,indexes)
            block = int((at-start)/M)//5*5
            vol = x.ratio(rows,start,block,frozen['volumes'][symbol])
            if not context or vol is None:
                return dict(outcome='missing_context')
            if not (10<=last['c']<=150 and x.f.combined_market(context) and vol>=1.25
                    and last['c']>max(last['o'],prefix[-2]['c'],level)):
                return dict(outcome='rejected')
            if last['c']>level+2*span:
                return dict(outcome='extended')
            if x.pressure(prefix[-5:])<=0 or x.pressure(prefix[-3:])<=0:
                return dict(outcome='fading')
            q,update,status = quote_reader(symbol,at,frozen['feed'])
            if not q:
                return dict(outcome='missing_quote')
            c = x.candidate(symbol,at,prefix,context,vol,pattern,q,True)
            if not c:
                return dict(outcome='rejected')
        c = dict(c,technicals=tech.analyze(prefix if n else bars,c))
        result = dict(c,**x.simulate(c,rows,update,flat,cutoff,False))
        if 'net' in result:
            exit_time = x.parse(result['exit_minute'])
            # Exclude exit-bar lows after a possible fill. Include the execution price.
            low = min([result['exit_price'],c['entry']]+[rows[at+i*M]['l']
                       for i in range(int((exit_time-at)/M))])
            result['adverse_cents_per_share'] = round(100*(c['entry']-low),3)
        return result
    outcomes = {'skip':dict(outcome='skip')}
    for rule in RULES[:-1]:
        if rule not in due:
            outcomes[rule] = dict(outcome='missing_bar' if gap else 'expired' if ended else 'waiting')
            continue
        n = due[rule]
        if n not in cache:
            cache[n] = evaluate(n)
        outcomes[rule] = cache[n]
    # Only delayed confirmations can be selected. No immediate purchase on a first signal.
    choice = p['choice']
    if choice=='immediate':
        choice='skip'
    current = outcomes[choice]
    state = 'WAIT'
    if choice=='skip':
        state = 'WAIT' if len(history)<MIN_HISTORY or p['observations']<MIN_HISTORY else 'AVOID'
    elif current.get('signal')=='qualified':
        state = 'BUY READY'
    elif current['outcome']=='waiting':
        state = 'RECONFIRM' if dip or failed else 'PULLBACK WATCH' if choice=='pullback' else 'WAIT'
    else:
        state = 'AVOID'
    if ended and state not in ('BUY READY','AVOID'):
        state = 'AVOID'
    screened_state = state
    if state=='BUY READY' and current['technicals']['reasons']:
        screened_state = 'AVOID'
    training = dict(dip=True if dip else False if ended and not gap else None,
                    failed=True if failed else False if ended and not gap else None,
                    scores={k:label(v) for k,v in outcomes.items()})
    return dict(key=key,symbol=symbol,first=t.isoformat(),profile=p,selected=choice,
                state=state,screened_state=screened_state,level=level,training=training,outcomes=outcomes)


def report(events,data,indexes,frozen,cutoff,clock,quote_reader=None):
    history = frozen.get('timing_history',{})
    day = frozen['window']['date']
    if any(d>=day for d in history):
        raise ValueError('Timing history overlaps evaluation')
    seen = set()
    episodes = []
    for event in sorted(events,key=lambda e:e[1]):
        if event[0] in seen:
            continue
        item = episode(event,data,indexes,frozen,cutoff,clock,history,quote_reader)
        if item:
            episodes.append(item)
            seen.add(event[0])
    portfolios = {}
    screens = {}
    for rule in (*RULES,'personalized'):
        candidates = [e['outcomes'][e['selected'] if rule=='personalized' else rule] for e in episodes]
        screens[rule] = {}
        for name in ('technical','top_pick'):
            picks = tech.screen(candidates,name=='top_pick')
            result = x.f.portfolio(dict(rows=picks))
            trades = [(c['symbol'],round(100*c['net']),c['qty']) for c in result['closed']]
            screens[rule][name] = dict(qualified=len(picks),completed=len(trades),trades=trades,
                rejected=dict(Counter(k for c in candidates if 'signal' in c for k in c['technicals']['reasons'])),
                counts=result['counts'],unpriced=result['unpriced'],cost_grid_cents=x.sensitivity(
                    sum(v for _,v,_ in trades),sum(q for _,_,q in trades)))
        ledger = x.f.portfolio(dict(rows=[c for c in candidates if 'signal' in c]))
        trades = ledger['closed']
        net = sum(round(100*c['net']) for c in trades)
        portfolios[rule] = dict(completed=len(trades),stops=sum(c['outcome']=='stop' for c in trades),
            outcomes=dict(Counter(c['outcome'] for c in candidates)),counts=ledger['counts'],unpriced=ledger['unpriced'],
            unknown=sum(label(c) is None for c in candidates),
            cost_grid_cents=x.sensitivity(net,sum(c['qty'] for c in trades)),
            adverse_cents=[c['adverse_cents_per_share'] for c in trades],
            trades=[(c['symbol'],round(100*c['net']),c['qty']) for c in trades])
    for book in portfolios.values():
        book['incremental_stress_cents']=book['cost_grid_cents']['2']-portfolios['immediate']['cost_grid_cents']['2']
        book['missed_winners']=sum(n>2*q and not any(s==a for a,_,_ in book['trades'])
                                   for s,n,q in portfolios['immediate']['trades'])
    if clock>=x.parse(frozen['window']['close']):
        history = {**history,day:{e['key']:e['training'] for e in episodes}}
    return dict(screens=screens,episodes=episodes,portfolios=portfolios,
                history={d:history[d] for d in sorted(history)[-120:]})


def previous(payload, frozen):
    if (payload.get('status')!='closed' or payload.get('mode')!='PAPER_DRY_RUN'
            or payload.get('orders_submitted')!=0 or payload.get('feed')!=frozen['feed']
            or payload['session']>=frozen['window']['date']):
        raise ValueError('Invalid timing archive')
    history = payload['timing']['history']
    if not history or max(history)!=payload['session']:
        raise ValueError('Timing date inconsistent')
    return history


def compare(reports):
    """Paired closed-session summaries. Exclude overlapping or partial observations."""
    days = {}
    feed = None
    for r in reports:
        if r['status']!='closed':
            continue
        if r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0 or feed not in (None,r['feed']):
            raise ValueError('Incompatible timing report')
        feed = r['feed']
        if days.setdefault(r['session'],r)!=r:
            raise ValueError('Conflicting timing reports')
    if not days:
        raise ValueError('No closed timing reports')
    results = {}
    for rule in (*RULES,'personalized'):
        trades,adverse = [],[]
        unknown = missed = stops = 0
        for day,r in sorted(days.items()):
            b = r['timing']['portfolios'][rule]
            trades.extend((day,*trade) for trade in b['trades'])
            adverse.extend(b['adverse_cents'])
            stops += b['stops']
            missed += b['missed_winners']
            unknown += b['unknown']
        if rule=='immediate':
            inverse = [(d,s,-v,-q) for d,s,v,q in trades]
        delta = x.summary(trades+inverse)
        del delta['break_even_extra_cents']
        results[rule] = dict(x.summary(trades),completed=len(trades),stops=stops,
                             adverse_cents_max=max(adverse,default=None),
                             unknown=unknown, missed_winners=missed,incremental=delta)
        results[rule]['screens']={}
        for name in ('technical','top_pick'):
            books = [(day,r['timing']['screens'][rule][name]) for day,r in sorted(days.items())]
            picks = [(day,*trade) for day,b in books for trade in b['trades']]
            change = x.summary(picks+[(d,s,-v,-q) for d,s,v,q in trades])
            del change['break_even_extra_cents']
            results[rule]['screens'][name]=dict(x.summary(picks),completed=len(picks),
                unknown=sum(b['counts'].get('unknown',0) for _,b in books),incremental=change)
    return dict(sessions=sorted(days),feed=feed,results=results)


if __name__=='__main__':
    import json,sys
    print(json.dumps(compare(json.loads(x.Path(p).read_text()) for p in sys.argv[1:]),indent=2))
