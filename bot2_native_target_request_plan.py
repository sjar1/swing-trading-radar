"""Pure bounded request proposal for a prospective same-target comparison.

Not a runner, no network/credential access. A separate approved diagnostic
must authenticate the actual transport, clocks, immutable frozen artifact and
once-only execution. No order endpoints or provider subscriptions.
"""
from datetime import timedelta
from bot2_crossfeed_asof import _dt,M
from bot2_native_context_receipts import proposal as context_proposal, ENDPOINT
from bot2_native_context_rolling50 import SOURCE, STEP, select_targets
from bot2_native_technical_challenger import MIN_BARS
from bot2_ranked_data_challenger import digest, freeze

VERSION='native_target_request_plan_v1'
S=timedelta(seconds=1)
MAX_PER_DECISION=14
MAX_TWO_DECISIONS=28


def _bars(names,start,end,frame,feed='iex'):
    return dict(endpoint=ENDPOINT,names=tuple(names),params=dict(symbols=','.join(names),
                timeframe=frame,feed=feed,adjustment='raw',start=start.isoformat(),
                end=end.isoformat(),limit=10000))


def proposal(snapshot,published,prior,decision,selection_at,context_receipts):
    p=freeze(snapshot,published,prior);o,d,s=map(_dt,(p['opening'],decision,selection_at))
    chosen=select_targets(snapshot,published,prior,d,s,context_receipts)
    blocks=int((d-STEP-o)//STEP)
    if blocks<MIN_BARS:raise ValueError('insufficient native technical time')
    ctx=context_proposal(snapshot,published,prior,d)
    if not d-STEP<s<d:raise ValueError('invalid selection time')
    detailed={}
    if chosen:
        detailed['native_history']=_bars(chosen,o,d-STEP-S,'5Min')
        for i in range(0,len(chosen),25):
            detailed['minute_control_'+str(i//25)]=_bars(chosen[i:i+25],o,d-M-S,'1Min')
        detailed['spy_volatility']=_bars(('SPY',),d-21*M,d-6*M+M-S,'1Min')
        detailed['target_quote']=dict(endpoint='/v2/stocks/quotes/latest',names=chosen,
                                      params=dict(symbols=','.join(chosen),feed='iex'))
    mature={}
    for i,t in enumerate((d-21*M,d-6*M)):
        for j,b in enumerate(ctx['batches']):
            mature[f'sip_{i}_{j}']=_bars(b['names'],t,t+M-S,'1Min','sip')
    slots=len(ctx['batches'])+len(detailed)+len(mature)
    if slots>MAX_PER_DECISION:raise AssertionError('request cap')
    return dict(version=VERSION,snapshot_id=p['snapshot_id'],decision=d.isoformat(),
        selection_at=s.isoformat(),selected_sha256=digest(chosen),selected_count=len(chosen),
        native_blocks=blocks,context=ctx['batches'],detailed=detailed,
        reference=mature,reference_not_before=(d+20*M).isoformat(),
        target_quote_not_before=(d-1.25*S).isoformat(),max_requests=slots,
        retries=0,network_calls=0,execution_admitted=False)


def normalize_native_history(plan,receipt):
    """Exact full-prefix IEX native batch only, pre-decision receipt.
    Reject truncated responses; a missing named symbol/bar remains missing.
    Explicit shares per 5 minutes from the requested native bar endpoint.
    """
    if (plan.get('version')!=VERSION or plan.get('network_calls')!=0 or
        'native_history' not in plan.get('detailed',{})):
        raise ValueError('unplanned history')
    b=plan['detailed']['native_history']
    names=tuple(b['names'])
    params=b['params']
    if (not 1<=len(names)<=50 or len(set(names))!=len(names)
        or len(names)!=plan['selected_count'] or digest(names)!=plan['selected_sha256']
        or type(plan['native_blocks']) is not int or not MIN_BARS<=plan['native_blocks']<=77):
        raise ValueError('bad target scope')
    o, end, d, selected=map(_dt,(params['start'],params['end'],plan['decision'],plan['selection_at']))
    if (b!=_bars(names,o,d-STEP-S,'5Min') or end!=d-STEP-S or
            (d-STEP-o)//STEP!=plan['native_blocks'] or not d-STEP<selected<d):
        raise ValueError('request plan mismatch')
    if receipt.get('endpoint')!=b['endpoint'] or receipt.get('params')!=params:
        raise ValueError('actual request differs')
    req,rec=map(_dt,(receipt['requested_at'],receipt['received_at']))
    if not selected<=req<=rec<d:raise ValueError('late or preselection')
    data=receipt['payload']
    if (not isinstance(data,dict) or 'next_page_token' not in data or data['next_page_token'] not in (None,'')
        or not isinstance(data.get('bars'),dict) or set(data['bars'])-set(names)):
        raise ValueError('invalid or paginated native history')
    out=[]
    for name,rows in data['bars'].items():
        if not isinstance(rows,list) or len(rows)>plan['native_blocks']:raise ValueError('invalid rows')
        seen=set()
        for row in rows:
            t=_dt(row['t'])
            if not o<=t<d-STEP or (t-o)%STEP or t in seen:raise ValueError('invalid native label')
            seen.add(t)
            out.append(dict(source=SOURCE,symbol=name,label=t,revision_at=req,received_at=rec,
                            volume_unit='shares_per_5min',**{k:row.get(k) for k in ('o','h','l','c','v')}))
    return out
