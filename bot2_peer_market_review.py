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
from bot2_peer_breadth import CELLS,THRESHOLDS,EVENTS,ENDPOINT_ALTERNATIVES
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



def validate_temporal(section,range_data):
    """Validate new reason partitions against original authenticated margins."""
    if section.get('status')!='ok':return None
    a=section['data'];groups=range_data['groups'];out={}
    if a['entry_boundaries']!=range_data['entry_boundaries'] or set(a['groups'])!=set(groups):
        raise ValueError('Temporal boundary denominator')
    for g in ('universe','quality_cohort'):
        n=groups[g]['symbols'];rows=a['groups'][g];alts=groups[g]['alternatives']
        expected=range_data['entry_boundaries']
        if len(rows)!=expected:raise ValueError('Missing temporal rows')
        for i,row in enumerate(rows):
            o=alts['original_minute']['boundary_rows'][i];h=alts['hybrid_range']['boundary_rows'][i];nc=alts['native_close']['boundary_rows'][i]
            if row['time']!=o['time'] or row['symbols']!=n:raise ValueError('Temporal identity')
            anchors=partition(row['anchor_pairs'],[a+'_'+b for a in ('valid','absent','invalid') for b in ('valid','absent','invalid')],n)
            why=partition(row['range_reasons'],('original_exact','original_exact_conflict','range_separated','range_overlap','invalid_minute','native_conflict','native_unavailable'),n)
            ref=partition(row['hybrid_reference'],('agree','disagree','unknown','unavailable'),n)
            bound=row['native_close_observed_hybrid_unresolved'];sip=row['sip_minute_observed']
            if (anchors['valid_valid']!=o['distinct_observed'] or why['original_exact']+why['original_exact_conflict']!=o['distinct_observed']
                or why['range_separated']!=h['added'] or o['distinct_observed']+why['range_separated']!=h['distinct_observed']
                or ref['unavailable']!=n-h['distinct_observed'] or not integer(sip,n)
                or not ref['agree']+ref['disagree']<=sip<=n-ref['unknown']
                or not integer(bound,n) or not max(0,nc['distinct_observed']-h['distinct_observed'])<=bound<=min(nc['distinct_observed'],n-h['distinct_observed'])):
                raise ValueError('Temporal reason contradiction')
            if g=='quality_cohort':
                u=out['universe'][i]
                if (any(row[k]>u[k] for k in ('native_close_observed_hybrid_unresolved','sip_minute_observed'))
                    or any(v>u[k].get(sub,0) for k in ('anchor_pairs','range_reasons','hybrid_reference') for sub,v in row[k].items())):
                    raise ValueError('Temporal cohort outside universe')
        out[g]=rows
    return out



def validate_temporal_quotes(section,quote_data):
    if section.get('status')!='ok':return None
    a=section['data'];groups=quote_data['evaluation']['groups'];times=quote_data['capture']['sampled_times'];out={}
    if a['sampled_boundaries']!=len(times) or set(a['groups'])!=set(groups):
        raise ValueError('Temporal quote denominator')
    for g in ('universe','quality_cohort'):
        n=groups[g]['symbols'];rows=a['groups'][g];alts=groups[g]['alternatives']
        if [r['time'] for r in rows]!=times:raise ValueError('Temporal sampled identities')
        for i,row in enumerate(rows):
            if row['symbols']!=n:raise ValueError('Temporal quote roster')
            o=alts['original_minute']['boundary_rows'][i];q=alts['quote_band_hybrid']['boundary_rows'][i];h=alts['range_or_quote_band']['boundary_rows'][i]
            for key,count,qo,ho in (('all',n,q['distinct_observed'],h['distinct_observed']),
                                  ('original_missing',n-o['distinct_observed'],q['added'],h['added'])):
                book=row[key]
                f=partition(book['first'],ALL_STATES,count);l=partition(book['last'],ALL_STATES,count)
                if (book['pairs']!=count or book['quote_band_observed']!=qo or book['combined_observed']!=ho
                    or not integer(book['both_fresh'],count) or not max(0,f['fresh']+l['fresh']-count)<=book['both_fresh']<=min(f['fresh'],l['fresh'])):
                    raise ValueError('Temporal quote margin contradiction')
                if key=='original_missing' and (any(v>row['all'][anchor].get(k,0) for anchor,part in (('first',f),('last',l)) for k,v in part.items()) or book['both_fresh']>row['all']['both_fresh']):
                    raise ValueError('Temporal quote missing outside roster')
                if g=='quality_cohort':
                    u=out['universe'][i][key]
                    if (any(v>u[anchor].get(k,0) for anchor,part in (('first',f),('last',l)) for k,v in part.items()) or book['both_fresh']>u['both_fresh']):
                        raise ValueError('Temporal quote cohort outside universe')
        # Only sum endpoint states when each requested endpoint belongs to one
        # sample pair. Otherwise repeated endpoints cannot be counted twice.
        if 2*len(times)==quote_data['capture']['unique_endpoints']:
            counts=Counter()
            for row in rows:counts.update(row['all']['first']);counts.update(row['all']['last'])
            if counts!=Counter(quote_data['group_endpoint_status'][g]):raise ValueError('Temporal quote endpoints inconsistent with receipt')
        out[g]=rows
    return out



def validate_endpoint_recovery(section,quote,temporal,quote_detail,times,n,c,need):
    """Validate additions against exact baseline sample and cause margins."""
    if section.get('status')!='ok':return None
    a=section['data'];base=quote['evaluation'];z=a['evaluation']
    if a['version']!='strict_endpoint_complement_v1' or set(a['incremental'])!={'universe','quality_cohort'} or temporal is None or quote_detail is None:
        raise ValueError('Endpoint challenger version or context missing')
    checked=eval_audit(z,times,ENDPOINT_ALTERNATIVES,n,c,need,True)
    if z['dia_joint_context']!=base['dia_joint_context'] or z['quote_pair_support']!=base['quote_pair_support']:
        raise ValueError('Endpoint challenger altered quote evidence')
    out={}
    for g,size in (('universe',n),('quality_cohort',c)):
        alts=z['groups'][g]['alternatives'];old=base['groups'][g]['alternatives'];rows=a['incremental'][g]
        if [r['time'] for r in rows]!=times:raise ValueError('Endpoint sample mismatch')
        for key in ('original_minute','range_or_quote_band'):
            if times and alts[key]!=old[key]:raise ValueError('Endpoint control changed')
        detail={r['time']:r for r in temporal[g]}
        for i,row in enumerate(rows):
            before=alts['range_or_quote_band']['boundary_rows'][i];after=alts['endpoint_complement']['boundary_rows'][i]
            k=row['additional'];u=row['baseline_unavailable']
            if (row['symbols']!=size or u!=size-before['distinct_observed'] or not integer(k,u)
                or k!=after['distinct_observed']-before['distinct_observed']
                or k>detail[row['time']]['range_reasons'].get('native_unavailable',0)
                or after['lost']!=before['lost'] or after['original_observed']!=before['original_observed']):
                raise ValueError('Endpoint incremental margin mismatch')
            sources=partition(row['source'],('first_quote_only','last_quote_only'),k)
            missing=quote_detail[g][i]['original_missing']
            if sources['first_quote_only']>missing['first'].get('fresh',0) or sources['last_quote_only']>missing['last'].get('fresh',0):
                raise ValueError('Endpoint additions exceed eligible quote evidence')
            partition(row['reference'],('agree','disagree','unknown'),k)
            if g=='quality_cohort':
                urow=out['universe']['incremental'][i]
                if k>urow['additional'] or any(v>urow[x].get(y,0) for x in ('source','reference') for y,v in row[x].items()):
                    raise ValueError('Endpoint cohort outside universe')
        if times:
            for ref in ('agree','disagree','unknown'):
                if sum(r['reference'].get(ref,0) for r in rows)!=alts['endpoint_complement']['distinct'].get('recovered_ref_'+ref,0)-alts['range_or_quote_band']['distinct'].get('recovered_ref_'+ref,0):
                    raise ValueError('Endpoint reference difference mismatch')
        out[g]=dict(alternatives=checked[g],incremental=rows)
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
    detail=validate_temporal(report.get('peer_temporal_detail',{}),a)
    for group,short in (('universe','universe'),('quality_cohort','cohort')):
        g=all_groups[group]
        if full and (g['original_minute']['distinct']['observed']!=existing['distinct_support']['iex']['minute'][short] or g['native_close']['distinct']['observed']!=existing['distinct_support']['iex']['native'][short]):raise ValueError('Original full-market aggregate mismatch')
    if quotes.get('status')!='ok':return dict(status='range_only',range=all_groups,temporal_detail=detail,reason='Quote diagnostic unavailable')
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
    quote_detail=validate_temporal_quotes(report.get('peer_temporal_quote_detail',{}),z)
    endpoint=validate_endpoint_recovery(report.get('peer_endpoint_recovery',{}),z,detail,quote_detail,times,n,c,need)
    for group in q:
        for label in RANGE:
            if times:
                old={row['time']:row for row in a['groups'][group]['alternatives'][label]['boundary_rows']}
                new=z['evaluation']['groups'][group]['alternatives'][label]['boundary_rows']
                if [old[t] for t in times]!=new:raise ValueError('Range and sampled baseline mismatch')
    return dict(status='measured' if b else 'range_only',session=base['session'],through=base['through'],capture_status=base['status'],quote_capture=m,group_endpoint_status=gr,
                full_range=all_groups,sampled=q,temporal_detail=detail,temporal_quote_detail=quote_detail,endpoint_recovery=endpoint,dia_joint_context=z['evaluation']['dia_joint_context'],quote_pair_support=z['evaluation']['quote_pair_support'],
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



def temporal_compare(first,frozen,first_published,second,second_frozen,second_published):
    """Diff exact entry boundaries; never subtract cumulative minute totals.

    Existing published aggregate rows are compared, not assumed identical.
    Separate common, new, and revised common rows. Native-only overlap bounds
    use marginal counts and do not identify symbols or assert repairability.
    """
    a=review(first,frozen,first_published);b=review(second,second_frozen,second_published)
    if (first['session']!=second['session'] or first['snapshot_id']!=second['snapshot_id']
            or not timestamp(first_published)<timestamp(second['captured_at'])<=timestamp(second_published)):
        raise ValueError('Require independent ordered same-session receipts')
    range_a=first.get('peer_range_recovery',{});range_b=second.get('peer_range_recovery',{})
    if a['status'] not in ('measured','range_only') or b['status'] not in ('measured','range_only') or any(r.get('status')!='ok' for r in (range_a,range_b)):
        return dict(status='unavailable',reason='Validated native range receipts required',independent_days_added=0)
    x,y=(r['data']['groups'] for r in (range_a,range_b));need=range_b['data']['required_distinct_for_all_targets'];groups={}
    def indexed(g):
        return {l:{r['time']:r for r in g['alternatives'][l]['boundary_rows']} for l in RANGE} if g['alternatives'] else {l:{} for l in RANGE}
    def summarize(d,times,n):
        v={l:[d[l][t] for t in times] for l in RANGE}
        count=len(times)
        if not count:return dict(boundaries=0)
        totals={l:sum(r['distinct_observed'] for r in rows) for l,rows in v.items()}
        h=v['hybrid_range'];original=v['original_minute'];native=v['native_close']
        lo=sum(max(0,nr['distinct_observed']-hr['distinct_observed']) for nr,hr in zip(native,h))
        hi=sum(min(nr['distinct_observed'],n-hr['distinct_observed']) for nr,hr in zip(native,h))
        return dict(boundaries=count,symbols=n,observed=totals,average={l:s/count for l,s in totals.items()},
                    added=sum(r['added'] for r in h),lost=sum(r['lost'] for r in h),
                    all_target_gate_pass={l:sum(r['target_gate_pass']==n for r in rows) for l,rows in v.items()},
                    deficit=sum(max(0,need-r['full_market_observed']) for r in h),
                    hybrid_full_market_min=min(r['full_market_observed'] for r in h),hybrid_full_market_max=max(r['full_market_observed'] for r in h),
                    native_close_observed_hybrid_unknown_bounds=[lo,hi])
    common=None;new=None
    for g in x:
        u,w=indexed(x[g]),indexed(y[g]);times=set(u['original_minute']);later=set(w['original_minute'])
        if not times<=later or (times and later-times and min(later-times)<=max(times)):
            raise ValueError('Later receipt must extend the earlier range')
        common=sorted(times);new=sorted(later-times);n=y[g]['symbols']
        early=summarize(u,common,n);repeated=summarize(w,common,n);added=summarize(w,new,n)
        d=None
        if common and new:
            d={k:added['average'][k]-repeated['average'][k] for k in RANGE}
            d['net_proxy_per_boundary']=(added['added']-added['lost'])/len(new)-(repeated['added']-repeated['lost'])/len(common)
        detail=None
        if a.get('temporal_detail') is not None and b.get('temporal_detail') is not None:
            ax={r['time']:r for r in a['temporal_detail'][g]};by={r['time']:r for r in b['temporal_detail'][g]}
            def sum_reasons(ts,rows):
                result=Counter()
                for t in ts:result.update(rows[t]['range_reasons'])
                return dict(result)
            detail=dict(common_identical=sum(ax[t]==by[t] for t in common),earlier=sum_reasons(common,ax),common_later=sum_reasons(common,by),new_later=sum_reasons(new,by))
        groups[g]=dict(earlier=early,common_later=repeated,new_later=added,temporal_reasons=detail,
            common_identical={l:sum(u[l][t]==w[l][t] for t in common) for l in RANGE},new_minus_repeated=d)
    q=None
    if a['status']==b['status']=='measured':
        q=compare_receipts(first,frozen,first_published,second,second_frozen,second_published)
        q['new_sampled_times']=sorted(set(b['quote_capture']['sampled_times'])-set(a['quote_capture']['sampled_times']))
        q['not_resampled_times']=sorted(set(a['quote_capture']['sampled_times'])-set(b['quote_capture']['sampled_times']))
    return dict(status='measured',session=first['session'],common_times=common,new_times=new,groups=groups,quote=q,
                independent_days_added=0,caveat='Same-day distinct boundary aggregate counts only; no raw identity, price, trade or independent-day inference.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(review(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))

