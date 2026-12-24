"""Offline repair-set ceilings: actual missing-input patterns or conservative bounds.

A repair is hypothetical restoration of authentic same-feed data, never a waiver,
substitution, quote, signal, or trade. Each capture is evaluated separately.
"""
import argparse
from itertools import combinations
import json
from pathlib import Path

from bot2_entry_window_review import REASONS, validate

LIVE_REASONS=sorted(REASONS-{'prior_volume_unavailable'})


def headroom(group, repairs):
    repairs=set(repairs)
    if not repairs<=REASONS:raise ValueError('Unknown repair')
    n=group['slots'];strict=group['strict_prequote_complete']
    sole=group['sole_missing_input_slots'];missing=group['missing_input_slots']
    base=strict+sum(sole.get(r,0) for r in repairs)
    multi=group['multiple_missing_inputs']
    if 'missing_input_patterns' in group:
        complete=sum(v for key,v in group['missing_input_patterns'].items()
                     if key=='-' or set(key.split('|'))<=repairs)
        return dict(lower=complete,upper=complete,method='exact_patterns')
    if len(repairs)<2 or not multi:
        return dict(lower=base,upper=base,method='exact_margins')
    outside=[missing.get(r,0)-sole.get(r,0) for r in REASONS-repairs]
    inside=[missing.get(r,0)-sole.get(r,0) for r in repairs]
    # Every multi-gap slot with any outside reason remains blocked. Union
    # bounds do not assume independence; each restored multi has >=2 inside.
    lo=base+max(0,multi-sum(outside))
    hi=base+min(multi-max(outside,default=0),sum(inside)//2)
    if not 0<=lo<=hi<=n:raise ValueError('Inconsistent repair bounds')
    return dict(lower=lo,upper=hi,method='exact_margins' if lo==hi else 'conservative_margins')


def analyze(report):
    if (report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0
            or report['raw_retention']!='temporary_runner_only'
            or report['status'] not in ('partial','closed')):
        raise ValueError('Expected read-only matched report')
    feeds={}
    for feed in ('iex','sip'):
        audit=validate(report,feed)
        if audit is None:
            feeds[feed]={'status':'unavailable'};continue
        groups={}
        for label,g in audit['groups'].items():
            repairs=LIVE_REASONS if feed=='iex' else sorted(REASONS)
            result={}
            for k in range(len(repairs)+1):
                for choice in combinations(repairs,k):
                    result['|'.join(choice) or '-']=headroom(g,choice)
            groups[label]={'slots':g['slots'],'repair_sets':result}
        feeds[feed]={'status':'ok','groups':groups}
    return dict(session=report['session'],status=report['status'],through=report['through'],
                feeds=feeds,interpretation='Hypothetical complete prequote inputs only. SIP is retrospective, never live. No quote or trading qualification, no rule changes.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('reports',nargs='+',type=Path)
    print(json.dumps([analyze(json.loads(f.read_text())) for f in p.parse_args().reports],indent=2))
