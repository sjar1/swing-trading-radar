"""Strict offline verifier for the one-time four-GET DIA quote-clock receipt.

The caller separately authenticates GitHub run/actor/attempt and artifact metadata.
No API client, raw quote extraction, trading authorization or SIP sign inference.
"""
from hashlib import sha256
from io import BytesIO
import json
import zipfile

SCHEMA_FIELDS=frozenset(('planned_anchors','planned_decisions','endpoint_status','pair_status',
    'raw_values_retained','orders_submitted','session','status','request_count','diagnostic_only',
    'reference_agreement','execution_admitted'))
ENDPOINT_STATES=frozenset(('fresh','late_or_stale','invalid','wide','unavailable',
    'access_or_throttle_stop','not_requested_halted','missed_window','unobserved'))
PAIR_STATES=frozenset(('separated','overlap_unknown','missing_pair'))

def _strict_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('duplicate JSON key')
        result[key]=value
    return result

def _counts(value,states,n):
    if (not isinstance(value,dict) or set(value)-states or
            any(type(v) is not int or not 0<=v<=n for v in value.values()) or sum(value.values())!=n):
        raise ValueError('invalid receipt partition')
    return {k:value.get(k,0) for k in sorted(states)}

def review(summary):
    """Two disjoint pairs of four anchors, no price/volume fields accepted."""
    if not isinstance(summary,dict) or set(summary)!=SCHEMA_FIELDS:raise ValueError('unexpected aggregate schema')
    if (summary['session']!='2026-12-30' or summary['status']!='completed_quote_diagnostic' or
        summary['diagnostic_only'] is not True or summary['raw_values_retained'] is not False or
        summary['execution_admitted'] is not False or summary['reference_agreement'] is not None or
        type(summary['orders_submitted']) is not int or summary['orders_submitted']!=0 or
        type(summary['planned_anchors']) is not int or summary['planned_anchors']!=4 or
        type(summary['planned_decisions']) is not int or summary['planned_decisions']!=2 or
        type(summary['request_count']) is not int or not 0<=summary['request_count']<=4):
        raise ValueError('wrong date, safety, launch scope or request count')
    endpoints=_counts(summary['endpoint_status'],ENDPOINT_STATES,4)
    pairs=_counts(summary['pair_status'],PAIR_STATES,2)
    if (endpoints['unobserved'] or endpoints['access_or_throttle_stop']>1 or
        (endpoints['not_requested_halted'] and not endpoints['access_or_throttle_stop']) or
        summary['request_count']!=4-endpoints['not_requested_halted']-endpoints['missed_window']):
        raise ValueError('inconsistent attempt accounting')
    fresh=endpoints['fresh'];complete=pairs['separated']+pairs['overlap_unknown']
    if not max(0,fresh-2)<=complete<=fresh//2:raise ValueError('inconsistent pair and endpoint counts')
    verdict=('all_pairs_separated' if pairs['separated']==2 else
             'incomplete_direction_support' if pairs['separated'] else 'no_direction_support')
    return dict(session=summary['session'],verdict=verdict,requests=summary['request_count'],
        fresh_endpoints=fresh,expected_endpoints=4,separated_pairs=pairs['separated'],expected_pairs=2,
        endpoints=endpoints,pairs=pairs,reference_known_pairs=0,reference_unknown_pairs=pairs['separated'],
        live_receipt_support_only=True,independent_reference_validation=False,trading_ready=False,orders_submitted=0)

def verify_archive(raw,*,expected_sha256,expected_size):
    """Bounded one-member authenticated ZIP, digest comes from GitHub metadata."""
    if (not isinstance(raw,bytes) or type(expected_size) is not int or not 0<expected_size<=65536 or
        len(raw)!=expected_size or not isinstance(expected_sha256,str) or
        sha256(raw).hexdigest()!=expected_sha256.removeprefix('sha256:')):
        raise ValueError('archive size or digest mismatch')
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        if archive.namelist()!=['summary.json'] or not 0<archive.getinfo('summary.json').file_size<=8192:
            raise ValueError('unexpected archive member')
        data=json.loads(archive.read('summary.json'),object_pairs_hook=_strict_object)
    return review(data)
