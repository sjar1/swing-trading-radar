"""No-network latency-only counterfactual on authenticated six-batch IEX reports.

Preserves request membership and observed service times. Parallel waves are an
idealized scheduling model, not measured provider behavior or recovered quotes.
No extrapolation from the two traces to trade qualification or profitability.
"""
from math import isfinite
from bot2_data_confidence import timestamp
from bot2_quote_peer_budget import review as quote_review

SIZES=(100,100,100,100,74,30)
PLANS={'serial':((0,),(1,),(2,),(3,),(4,),(5,)),
       'two_wide':((0,1),(2,3),(4,),(5,)),
       'approved_three_two_one':((0,1,2),(3,4),(5,))}

def model(durations,waves,*,budget=4.0):
    if (len(durations)!=6 or any(type(x) not in (float,int) or not isfinite(x) or x<0 for x in durations)
        or type(budget) not in (float,int) or not isfinite(budget) or budget<=0
        or any(not 1<=len(w)<=3 for w in waves)
        or tuple(i for w in waves for i in w)!=tuple(range(6)) or waves[-1]!=(5,)):
        raise ValueError('bounded ordered six-batch schedule required')
    elapsed=0.;receipts=[]
    for wave in waves:
        receipts.extend(elapsed+durations[i] for i in wave)
        elapsed+=max(durations[i] for i in wave)
    return dict(ideal_elapsed_seconds=elapsed,deadline_headroom_seconds=budget-elapsed,
                all_before_fixed_cutoff=elapsed<budget,
                modeled_names_received_before_cutoff=sum(n for n,t in zip(SIZES,receipts) if t<budget),
                maximum_post_receipt_age_at_completion_seconds=max(elapsed-t for t in receipts),
                weighted_post_receipt_age_at_completion_seconds=sum(n*(elapsed-t) for n,t in zip(SIZES,receipts))/sum(SIZES))

def replay(report,frozen,published):
    base=quote_review(report,frozen,published)
    if base['status']!='measured' or base['common_cutoff'] is None:
        return dict(status='unavailable',reason='authenticated common-cutoff receipts required')
    q=report['latest_iex_quotes']['data'];b=q['batches']
    if tuple(x['requested'] for x in b)!=SIZES:raise ValueError('wrong measured batch shape')
    clock=timestamp(q['started']);last=clock;dur=[]
    for x in b:
        rec=timestamp(x['received_at']);d=x['duration_seconds']
        if type(d) not in (int,float) or not isfinite(d) or d<0 or d>(rec-last).total_seconds()+.002:
            raise ValueError('inconsistent measured service time')
        dur.append(d);last=rec
    if last>timestamp(q['completed']):raise ValueError('receipt past completion')
    models={k:model(dur,w) for k,w in PLANS.items()}
    return dict(status='latency_counterfactual_only',session=base['session'],snapshot_id=base['snapshot_id'],
                actual_elapsed_seconds=base['elapsed_seconds'],actual_common_fresh_5s=base['common_cutoff']['universe']['within_5s'],
                actual_own_fresh_5s=base['own_receipt']['universe']['within_5s'],
                actual_age_only_penalty=base['common_age_penalty'],own_fresh_shortfall=base['own_fresh_shortfall'],
                plans=models,extra_requests=0,admitted_for_execution=False,
                caveat='Ideal unchanged service times; modeled receipt counts are NOT fresh quotes. Parallel contention, provider source timestamps, missing and conflicting directions are unknown.')
