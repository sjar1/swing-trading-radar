"""Research only: wider valid bid/ask intervals for *direction*, never execution.

A quote excluded by the existing 0.2% spread limit is not eligible for entry
or a mark. Test the distinct hypothesis that two observed price envelopes can
be strictly separated even if one is wider. No midpoint from a wide quote,
no missing trade-price reconstruction, no gate/rule change. Inputs must be
actual transient IEX quotes; existing public aggregates cannot run this test.
"""
from math import ceil
from bot2_gap_retry import quote_band
import bot2_peer_breadth as p
from bot2_data_confidence import timestamp,valid


def context_envelope(rows,stamp):
    band,status=quote_band(rows,stamp)
    if status!='wide_quote':return band,status
    # quote_band already proved sorted timestamps, strict prior endpoint,
    # positive finite bid/ask AND sizes, uncrossed and unambiguous latest.
    # Recover only the actual observed interval; never use its midpoint.
    latest=next(q for q in reversed(rows) if timestamp(q['t'])<stamp)
    return (latest['bp'],latest['ap']),'wide_context_only'


def envelope_direction(first,last,first_band,last_band):
    original=p.c._direction(first,last)
    if original is not None:return original
    def choose(bar,band):
        if bar is not None:return (bar['c'],bar['c']) if valid(bar) else None
        if band is not None and (not isinstance(band,(tuple,list)) or len(band)!=2 or
                                 not all(p.c.cohort.positive(x) for x in band) or band[0]>=band[1]):
            raise ValueError('Invalid context-only quote interval')
        return band
    return p.separated(choose(first,first_band),choose(last,last_band))


def shadow(snapshot,left,right,minute,native,raw_quotes,decisions):
    """Test baseline, strict and context-only wider intervals side by side.

    The input quote lists are supplied by a future separately authorized
    in-run diagnostic. Never fetch data or publish raw observations here.
    """
    names=set(snapshot['volumes']);strict={};wide={};eligible={t for d in decisions for t in (d-15*p.c.M,d)}
    if set(raw_quotes)-eligible or any(set(rows)-names for rows in raw_quotes.values()):raise ValueError('Foreign quote sample')
    for t in eligible:
        strict[t]={};wide[t]={}
        for s,rows in raw_quotes.get(t,{}).items():
            b,status=context_envelope(rows,t)
            if b is not None:
                wide[t][s]=b
                if status=='fresh':strict[t][s]=b
    maps=p.recovery_maps(snapshot,left,minute,native,strict,decisions)
    for stamp,alt in maps.items():
        t=timestamp(stamp);alt['wide_context_band_hybrid']={};alt['range_or_wide_context_band']={}
        for s in names:
            first,last=minute[s].get(t-16*p.c.M),minute[s].get(t-p.c.M)
            original=alt['original_minute'][s]
            extended=envelope_direction(first,last,wide[t-15*p.c.M].get(s),wide[t].get(s))
            _,_,native_hybrid,reason=p.range_direction(first,last,native[s].get(t-20*p.c.M),native[s].get(t-5*p.c.M))
            alt['wide_context_band_hybrid'][s]=extended
            alt['range_or_wide_context_band'][s]=original if original is not None else (None if reason in ('native_conflict','invalid_minute') else p.union_direction(native_hybrid,extended))
    z=p.recovery_audit(snapshot,maps,right)
    return dict(status='research_only',evaluation=z,caveat='Wider uncrossed intervals are deliberately NOT allowed for executions or original price gates. Disjoint intervals are only a proxy for trade direction; compare false passes, disagreements and unknowns before consideration.')


def opportunity_bounds(validated):
    """Bounds from existing endpoint/pair aggregate margins, not recoveries.

    Each sampled endpoint is unique to one decision-pair in this calculation.
    A strict recovered original-missing pair needs at least one accepted
    fresh quote, so at most one wide endpoint can belong to it. A wide endpoint
    in an unresolved pair is not necessarily at the missing anchor or enough
    to provide a direction. Do not infer actual incremental coverage.
    """
    if validated.get('status')!='measured':return dict(status='unavailable')
    m=validated['quote_capture'];k=m['sampled_boundaries']
    if m['unique_endpoints']!=2*k:return dict(status='unavailable',reason='Non-disjoint sampled endpoints')
    out={}
    for group,counts in validated['quote_pair_support'].items():
        if group not in ('universe','quality_cohort'):raise ValueError('Unknown group')
        original=counts['original_present'];missing=counts['original_missing']
        w=validated['group_endpoint_status'][group].get('wide_quote',0)
        recovered=validated['sampled'][group]['quote_band_hybrid']['distinct'].get('recovered_proxy',0)
        unresolved=missing.get('expected_pairs',0)-recovered
        if unresolved<0:raise ValueError('Invalid missing-pair partition')
        max_present_nonfresh=2*original.get('neither_fresh',0)+original.get('one_fresh',0)
        lo=max(0,w-max_present_nonfresh-recovered);hi=min(w,2*unresolved)
        if lo>hi:raise ValueError('Infeasible wide-quote margins')
        out[group]=dict(wide_endpoints=w,unresolved_original_missing_pairs=unresolved,
             wide_endpoints_in_unresolved_pairs_bounds=[lo,hi],unresolved_pairs_containing_wide_endpoint_bounds=[ceil(lo/2),min(unresolved,hi)],
             additional_direction_proxy_bounds=[0,min(unresolved,hi)])
    return dict(status='bounded',groups=out,caveat='Potential wider interval exposure only, not price or direction recovery. No time/symbol identities and no evidence that wide intervals separate or agree with SIP.')
