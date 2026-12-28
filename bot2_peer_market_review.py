"""Offline verification of broad-market IEX recovery aggregate receipts.

Require the authenticated archive/frozen snapshot/publication outside this
module. Check every boundary denominator, target-excluded coverage gate,
reference risk partition, budget and original/range alignment. No data source,
prices, trading signals, order permissions or strategy changes.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from bot2_feed_overlap import audit
from bot2_data_cohort import rank
from bot2_gap_retry import peer_quote_plan,decision_times,PEER_QUOTE_REQUEST_CAP,PEER_QUOTE_WALL_SECONDS,PEER_QUOTE_PAGES_PER_BATCH
from bot2_peer_breadth import CELLS,THRESHOLDS,EVENTS
from bot2_peer_recovery_budget import review as original_budget
from bot2_data_confidence import timestamp

RANGE=('original_minute','native_close','native_envelope','hybrid_range')
QUOTES=RANGE+('quote_midpoint_hybrid','quote_band_hybrid','range_or_quote_band','range_and_quote_band')
ACCEPTED={'fresh','no_prior_quote','ambiguous_latest_quote','invalid_quote','wide_quote'}
ALL_STATES=ACCEPTED|{'not_requested','incomplete_batch','request_error'}
K=tuple(map(str,THRESHOLDS))


def integer(x,n):return type(x) is int and 0<=x<=n

def partition(row,keys,n):
    if set(row)-set(keys) or any(not integer(v,n) for v in row.values()) or sum(row.values())!=n:raise ValueError('Invalid aggregate partition')
    return Counter(row)


def eval_audit(a,times,labels,n,c,need,joint):
    if (a['entry_boundaries']!=len(times) or a['required_other_peers']!=need or a['required_distinct_for_all_targets']!=need+1 or
            set(a['groups'])!={'universe','quality_cohort'}):raise ValueError('Wrong recovery denominator')
    out={};universe=None
    for group,size in (('universe',n),('quality_cohort',c)):
        g=a['groups'][group];slots=size*len(times)
        if g['symbols']!=size or set(g['alternatives'])!=(set(labels) if times else set()):raise ValueError('Wrong alternatives or roster')
        out[group]={}
        for label,v in g['alternatives'].items():
            rows=v['boundary_rows'];d=v['distinct'];cv=v['coverage'];h=v['joint_headroom']
            if [r['time'] for r in rows]!=times or any(not integer(r['full_market_observed'],n) for r in rows):raise ValueError('Wrong boundary identities')
            original=g['alternatives']['original_minute']['boundary_rows']
            for i,r in enumerate(rows):
                if any(not integer(r[k],size) for k in ('distinct_observed','original_observed','added','lost','target_gate_pass','incremental_gate_pass','lost_gate_pass')):raise ValueError('Invalid boundary counts')
                if (r['original_observed']!=original[i]['distinct_observed'] or r['distinct_observed']!=r['original_observed']+r['added']-r['lost'] or r['added']>size-r['original_observed'] or r['lost']>r['original_observed']):raise ValueError('Original/recovered count mismatch')
                o=r['full_market_observed'];expected=size if o>need else size-r['distinct_observed'] if o==need else 0
                baseline=original[i]['target_gate_pass']
                if (r['target_gate_pass']!=expected or expected!=baseline+r['incremental_gate_pass']-r['lost_gate_pass'] or
                    (group=='universe' and o!=r['distinct_observed'])):raise ValueError('Target-excluded peer gate mismatch')
                if group=='quality_cohort':
                    u=universe[label]['boundary_rows'][i]
                    if o!=u['full_market_observed'] or any(r[k]>u[k] for k in ('distinct_observed','original_observed','added','lost','target_gate_pass','incremental_gate_pass','lost_gate_pass')):raise ValueError('Cohort outside universe')
                for k in K:
                    if (not all(integer(r[f][k],size) for f in ('breadth_pass','false_pass','unresolved_pass')) or
                        not r['false_pass'][k]+r['unresolved_pass'][k]<=r['breadth_pass'][k]<=expected):raise ValueError('Invalid breadth risk partition')
            obs=sum(r['distinct_observed'] for r in rows);added=sum(r['added'] for r in rows)
            if (d['expected']!=slots or d['observed']!=obs or d['unavailable']!=slots-obs or d.get('recovered_proxy',0)!=added or
                d.get('original_missing',0)!=slots-sum(r['original_observed'] for r in rows) or
                sum(d.get('recovered_ref_'+k,0) for k in ('agree','disagree','unknown'))!=added):raise ValueError('Distinct-support partition mismatch')
            if not sum(r['lost'] for r in rows)<=d.get('original_changed_or_unavailable',0)<=slots-d.get('original_missing',0):raise ValueError('Original direction change mismatch')
            if (cv['target_slots']!=slots or any(cv[k]!=sum(r[k] for r in rows) for k in ('target_gate_pass','incremental_gate_pass','lost_gate_pass')) or
                cv['all_targets_gate_pass_boundaries']!=sum(r['target_gate_pass']==size for r in rows) or
                cv['full_market_distinct_deficit']!=sum(max(0,need+1-r['full_market_observed']) for r in rows) or
                cv['full_market_min_observed']!=min(r['full_market_observed'] for r in rows) or cv['full_market_max_observed']!=max(r['full_market_observed'] for r in rows)):raise ValueError('Coverage partition mismatch')
            if set(v['directional_risk'])!=set(K):raise ValueError('Wrong threshold grid')
            for k,risk in v['directional_risk'].items():
                cells=partition(risk['cells'],CELLS,slots);br=risk['boundaries']
                if (sum(cells[x] for x in EVENTS['any_proxy_pass'])!=sum(r['breadth_pass'][k] for r in rows) or
                    cells['ref_fail_proxy_pass']!=sum(r['false_pass'][k] for r in rows) or
                    cells['ref_unknown_proxy_pass']!=sum(r['unresolved_pass'][k] for r in rows) or
                    br['any_proxy_pass']!=sum(r['breadth_pass'][k]>0 for r in rows) or
                    br['any_false_pass']!=sum(r['false_pass'][k]>0 for r in rows) or
                    br['any_unresolved_pass']!=sum(r['unresolved_pass'][k]>0 for r in rows) or br['with_targets']!=len(times) or
                    any(not integer(x,len(times)) for x in br.values())):raise ValueError('Risk partition mismatch')
            if joint:
                if (h is None or any(not integer(x,slots) for x in h.values()) or h['additional_total']!=h['additional_peer_only']+h['additional_peer_and_dia'] or h['strict_original_complete']+h['additional_total']>slots):raise ValueError('Invalid joint data headroom')
                for k in K:
                    if sum(h.get('new_context_pass_'+k+'_ref_'+s,0) for s in ('pass','fail','unknown'))>h['additional_total']:raise ValueError('Invalid context risk')
            elif h is not None:raise ValueError('Unexpected joint observations')
            out[group][label]=dict(distinct=d,coverage=cv,risk={k:dict(passes=sum(r['breadth_pass'][k] for r in rows),false_pass=sum(r['false_pass'][k] for r in rows),unresolved_pass=sum(r['unresolved_pass'][k] for r in rows)) for k in K},headroom=h)
        if group=='universe':universe=g['alternatives']
    if joint:
        dia=a['dia_joint_context'];p=a['quote_pair_support']
        if (sum(dia.get(k,0) for k in ('original_benchmark_complete','only_dia_missing','other_proxy_missing'))!=len(times) or
                not 0<=dia.get('band_direction',0)<=dia.get('fresh_quote_pair',0)<=dia.get('only_dia_missing',0) or sum(dia.get('band_reference_'+k,0) for k in ('agree','disagree','unknown'))!=dia.get('band_direction',0)):
            raise ValueError('Invalid DIA joint coverage')
        for group,size in (('universe',n),('quality_cohort',c)):
            books=p[group];total=size*len(times)
            if set(books)!={'original_present','original_missing'} or sum(b.get('expected_pairs',0) for b in books.values())!=total:raise ValueError('Invalid pair denominator')
            for b in books.values():
                e=b.get('expected_pairs',0)
                if sum(b.get(k,0) for k in ('both_fresh','one_fresh','neither_fresh'))!=e or any(not integer(x,e) for x in b.values()):raise ValueError('Invalid fresh pair partition')
                for method in ('midpoint','band'):
                    for source in ('iex','sip'):
                        if sum(b.get(method+'_'+source+'_'+k,0) for k in ('agree','disagree','unknown'))+b.get(method+'_abstain',0)!=b.get('both_fresh',0):raise ValueError('Invalid paired direction partition')
    elif a['dia_joint_context'] is not None or a['quote_pair_support'] is not None:raise ValueError('Unexpected quote comparison')
    return out


def review(report,frozen,published):
    base=audit(report,frozen,published);cut=timestamp(report['through']) if report['through'] else None
    if base['comparison_status']!='bounded' or cut is None:return dict(status='unavailable',reason='Matched report required')
    n=len(frozen['volumes']);c=len(rank(frozen));need=(75*(n-1)+99)//100
    full=[t.isoformat() for t in decision_times(frozen,cut)];existing=original_budget(report,frozen,published)
    if existing['status']!='measured':return dict(status='unavailable',reason='Original peer diagnostic required')
    ranges=report.get('peer_range_recovery',{});quotes=report.get('peer_quote_recovery',{})
    if ranges.get('status')!='ok':return dict(status='unavailable',reason='Native range recovery section missing')
    a=ranges['data'];all_groups=eval_audit(a,full,RANGE,n,c,need,False)
    for group,short in (('universe','universe'),('quality_cohort','cohort')):
        g=all_groups[group]
        if full and (g['original_minute']['distinct']['observed']!=existing['distinct_support']['iex']['minute'][short] or g['native_close']['distinct']['observed']!=existing['distinct_support']['iex']['native'][short]):raise ValueError('Original full-market aggregate mismatch')
    if quotes.get('status')!='ok':return dict(status='range_only',range=all_groups,reason='Quote diagnostic unavailable')
    z=quotes['data'];m=z['capture'];eligible,ds,stamps,batches=peer_quote_plan(frozen,cut);times=[t.isoformat() for t in ds];expected=(n+1)*len(stamps);planned=len(stamps)*len(batches)
    if (m['eligible_boundaries']!=eligible or m['sampled_boundaries']!=len(times) or m['sampled_times']!=times or m['unique_endpoints']!=len(stamps) or
        m['symbols_including_dia']!=n+1 or m['expected_symbol_endpoints']!=expected or m['planned_batches']!=planned or
        not integer(m['complete_batches'],planned) or not integer(m['requests'],PEER_QUOTE_REQUEST_CAP) or m['requests']<m['complete_batches'] or
        m['request_cap']!=PEER_QUOTE_REQUEST_CAP or m['wall_budget_seconds']!=PEER_QUOTE_WALL_SECONDS or m['per_batch_page_cap']!=PEER_QUOTE_PAGES_PER_BATCH):raise ValueError('Invalid quote-plan or budget')
    statuses=partition(m['endpoint_status'],ALL_STATES,expected);gr=z['group_endpoint_status']
    if set(gr)!={'universe','quality_cohort','DIA'}:raise ValueError('Invalid status group')
    u=partition(gr['universe'],ALL_STATES,n*len(stamps));co=partition(gr['quality_cohort'],ALL_STATES,c*len(stamps));dia=partition(gr['DIA'],ALL_STATES,len(stamps))
    if u+dia!=statuses or any(v>u[k] for k,v in co.items()):raise ValueError('Endpoint grouping mismatch')
    outcomes=m['batch_outcomes'];attempted=sum(outcomes.values())
    if (set(outcomes)-{'complete','incomplete_batch','request_error'} or any(not integer(v,planned) for v in outcomes.values()) or
        outcomes.get('complete',0)!=m['complete_batches'] or not attempted<=m['requests']<=attempted*PEER_QUOTE_PAGES_PER_BATCH):raise ValueError('Invalid page/capture counters')
    complete=sum(statuses[k] for k in ACCEPTED);sizes=sorted(len(b) for b in batches)*len(stamps);sizes.sort();b=m['complete_batches']
    if not sum(sizes[:b])<=complete<=sum(sizes[len(sizes)-b:]):raise ValueError('Batch completeness does not match endpoint evidence')
    state='empty_plan' if not stamps else 'complete' if b==planned else 'partial' if b else 'unavailable'
    if state!=m['status']:raise ValueError('Invalid capture state')
    q=eval_audit(z['evaluation'],times,QUOTES,n,c,need,True)
    for group in q:
        for label in RANGE:
            if times:
                old={row['time']:row for row in a['groups'][group]['alternatives'][label]['boundary_rows']}
                new=z['evaluation']['groups'][group]['alternatives'][label]['boundary_rows']
                if [old[t] for t in times]!=new:raise ValueError('Range and sampled baseline mismatch')
    return dict(status='measured' if b else 'range_only',session=base['session'],through=base['through'],capture_status=base['status'],quote_capture=m,group_endpoint_status=gr,
                full_range=all_groups,sampled=q,dia_joint_context=z['evaluation']['dia_joint_context'],quote_pair_support=z['evaluation']['quote_pair_support'],
                caveat='Validated aggregate count/coverage/risk identity only. Retrospective quote and native proxies are not observed minute closes or trading eligibility; unavailable/false/unresolved cases explicit.')


def compare_receipts(first,frozen,first_published,second,second_frozen,second_published):
    """Compare only exact common decision times, no pooling cumulative windows."""
    a=review(first,frozen,first_published);b=review(second,second_frozen,second_published)
    if (first['session']!=second['session'] or first['snapshot_id']!=second['snapshot_id'] or
            not timestamp(first_published)<timestamp(second['captured_at'])<=timestamp(second_published)):
        raise ValueError('Require independent same-session receipts and exact frozen identity')
    if a['status']!='measured' or b['status']!='measured':return dict(status='unavailable',reason='Two validated measured quote receipts required',independent_days_added=0)
    out={};x=first['peer_quote_recovery']['data']['evaluation']['groups'];y=second['peer_quote_recovery']['data']['evaluation']['groups']
    common=sorted(set(a['quote_capture']['sampled_times'])&set(b['quote_capture']['sampled_times']))
    for g in x:
        out[g]={}
        for label,v in x[g]['alternatives'].items():
            u={row['time']:row for row in v['boundary_rows']};w={row['time']:row for row in y[g]['alternatives'][label]['boundary_rows']}
            out[g][label]=dict(common_boundaries=len(common),aggregate_identical=sum(u[t]==w[t] for t in common),
                support_delta=[w[t]['distinct_observed']-u[t]['distinct_observed'] for t in common],
                gate_delta=[w[t]['target_gate_pass']-u[t]['target_gate_pass'] for t in common],
                false_pass_delta={k:[w[t]['false_pass'][k]-u[t]['false_pass'][k] for t in common] for k in K},
                unresolved_pass_delta={k:[w[t]['unresolved_pass'][k]-u[t]['unresolved_pass'][k] for t in common] for k in K})
    return dict(status='measured',session=first['session'],common_times=common,independent_days_added=0,groups=out,
                caveat='Exact common boundary aggregate repeatability only; no symbol-identity or independent-day claim.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(review(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
