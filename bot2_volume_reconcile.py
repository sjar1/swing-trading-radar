"""Offline coverage audit of one expanded IEX snapshot, including partials."""
from datetime import datetime, timedelta
import json, sys


def reconcile(r):
    if (r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0 or r['feed']!='iex'
            or r['status'] not in ('partial','closed')):
        raise ValueError('Expected IEX research snapshot')
    blocks=r['volume_probe']['blocks']
    watch=len(r['watch'])
    through=datetime.fromisoformat(r['through'])
    if through.date().isoformat()!=r['session'] or through.utcoffset() is None:
        raise ValueError('Invalid session')
    valid=current=prior=0
    for t,b in blocks.items():
        stamp=datetime.fromisoformat(t)
        if stamp.date()!=through.date() or stamp>through+timedelta(minutes=1):
            raise ValueError('Invalid block')
        values=[b.get(k,0) for k in ('valid','missing_current_volume','missing_prior_volume')]
        if any(type(n)!=int or n<0 for n in values) or sum(values)!=watch:
            raise ValueError('Block totals disagree')
        valid+=values[0]
        current+=values[1]
        prior+=values[2]
    total=watch*len(blocks)
    out=dict(session=r['session'],through=r['through'],status=r['status'],expected=total,
             minute_valid=valid,missing_current=current,missing_prior=prior,native_confirmed=None)
    probe=r.get('source_quality',{}).get('native_volume',{})
    if not total or probe.get('status')!='ok':
        return out
    p=probe['data']
    counts=[p[k] for k in ('comparable','disagree','extra_usable','extra_above_125','missing_native')]
    compared,conflict,extra,above,absent=counts
    if (any(type(n)!=int or n<0 for n in counts) or conflict>compared or above>extra
            or compared>valid or extra>current or compared+extra+absent+prior!=total):
        raise ValueError('Native probe and decision blocks do not reconcile')
    out.update(native_confirmed=compared-conflict+extra,conflicts=conflict,
               native_only=extra,above_125_extra=above,missing_native=absent)
    return out


if __name__=='__main__':
    with open(sys.argv[1]) as f:
        print(json.dumps(reconcile(json.load(f))))
