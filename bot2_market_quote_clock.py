"""Full frozen-universe quote clock, research only.

Use real pre-boundary IEX quotes to observe market context rather than infer
missing trades. No built-in network, credentials, orders, subscription, raw
persistence, or live-rule integration. Only quotes have actual receipt-time
proof; optional bar comparisons are retrospective event-time diagnostics.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from math import ceil
import re
from urllib.parse import urlencode
import bot2_data_cohort as cohort
import bot2_data_confidence as c
import bot2_dia_quote_clock as dia
import bot2_peer_breadth as breadth

M=timedelta(minutes=1)
S=timedelta(seconds=1)
VERSION='full_market_quote_clock_v1'
BENCHMARKS=('DIA','IWM','QQQ','SPY')
ENDPOINT='/v2/stocks/quotes/latest'
MAX_BATCH=100
MAX_STOCKS=500
MAX_REQUESTS=402

def _band(q,t,received):
    try:
        event=c.timestamp(q['t'])
        if not t-5*S<=event<=received:return 'late_or_stale',None
        if not all(cohort.positive(q[k]) for k in ('bp','ap','bs','as')) or not q['bp']<q['ap']:
            return 'invalid',None
        if q['ap']/q['bp']>1.002:return 'wide',None
        return 'fresh',(q['bp'],q['ap'])
    except (KeyError,TypeError,ValueError,OverflowError):
        return 'invalid',None

def _path(symbols):
    return ENDPOINT+'?'+urlencode({'symbols':','.join(symbols),'feed':'iex'})

class MarketQuoteClock:
    """One independent receipt per planned 5-minute anchor and frozen batch.

    Benchmark batch first, 500 stocks in five deterministic batches. A full
    session has 67 anchors, six batches each (max 402 GETs). Reuse each
    observation exactly 15 minutes later. Strict 5-second request/receipt/event
    window. No missing-symbol replacement, no retries, no use of delayed SIP.
    A caller may supply already authenticated batch receipts; capture() is an
    optional injected paced/sequential transport, never invoked automatically.
    """
    def __init__(self,snapshot):
        self.decisions,self.anchors=dia.plan(snapshot)
        self.snapshot_id=c.snapshot_id(snapshot)
        self.names=tuple(sorted(snapshot['volumes']))
        if not 6<=len(self.names)<=MAX_STOCKS or any(
            not re.fullmatch(r'[A-Z0-9][A-Z0-9.\-/]{0,15}',s) or s in BENCHMARKS for s in self.names):
            raise ValueError('invalid frozen symbols')
        batches=[BENCHMARKS]+[self.names[i:i+MAX_BATCH] for i in range(0,len(self.names),MAX_BATCH)]
        self.batches=tuple(batches)
        self._symbolset=frozenset(self.names+BENCHMARKS)
        if len(self.anchors)*len(self.batches)>MAX_REQUESTS:raise ValueError('request cap')
        self._book={}
        self._attempts=set()
        self._halted=False
        self._requests=0
    def _key(self,anchor,batch):
        t=c.timestamp(anchor);b=tuple(batch)
        if t not in self.anchors or b not in self.batches or (t,b) in self._attempts:
            raise ValueError('foreign or duplicate anchor/batch')
        return t,b
    def _finish(self,t,b,status):
        self._attempts.add((t,b))
        self._book.setdefault(t,{}).update({s:(status,None) for s in b})
    def record(self,anchor,batch,receipt):
        """Validate one actual provider receipt, not a historical quote lookup."""
        t,b=self._key(anchor,batch)
        self._finish(t,b,'unavailable')
        if receipt is None:return
        if not isinstance(receipt,dict) or receipt.get('feed')!='iex' or receipt.get('path')!=_path(b):
            raise ValueError('foreign source/path')
        try:requested,received=map(c.timestamp,(receipt['requested_at'],receipt['received_at']))
        except (KeyError,TypeError,ValueError,OverflowError):
            self._book[t].update({s:('invalid',None) for s in b});return
        if not t-5*S<=requested<=received<t:
            self._book[t].update({s:('late_or_stale',None) for s in b});return
        payload=receipt.get('quotes')
        if not isinstance(payload,dict) or set(payload)-set(b):
            self._book[t].update({s:('invalid_payload',None) for s in b});return
        for s in b:
            self._book[t][s]=_band(payload[s],t,received) if s in payload else ('unavailable',None)
    def capture(self,anchor,batch,*,get,now):
        """Optional injected read-only GET. One attempt, never retry."""
        t,b=self._key(anchor,batch)
        if self._halted:self._finish(t,b,'not_requested_halted');return
        requested=c.timestamp(now())
        if requested<t-5*S:return 'not_due'
        if requested>=t:self._finish(t,b,'missed_window');return
        if self._requests>=MAX_REQUESTS:raise ValueError('request cap reached')
        self._requests+=1
        try:
            response=get(_path(b))
            received=c.timestamp(now())
        except Exception as e:
            if getattr(e,'code',None) in (401,403,429) or getattr(e,'status_code',None) in (401,403,429):
                self._halted=True;self._finish(t,b,'access_or_throttle_stop')
            else:self._finish(t,b,'unavailable')
            return
        self.record(t,b,dict(feed='iex',path=_path(b),requested_at=requested,received_at=received,
                             quotes=response.get('quotes') if isinstance(response,dict) else None))
    def capture_wave(self,anchor,batches,*,get,now):
        """At most three concurrent injected GETs, no retry and no new wave
        after an auth/throttle response. Each request has independent actual
        timestamps; a slow response never becomes a timely receipt. Caller
        must enforce a transport timeout; no live transport is configured.
        Already-in-flight work cannot be canceled with a data response.
        """
        if not 1<=len(batches)<=3 or len(set(batches))!=len(batches):
            raise ValueError('invalid parallel wave')
        keys=[self._key(anchor,b) for b in batches]
        if self._halted:
            for t,b in keys:self._finish(t,b,'not_requested_halted')
            return
        if self._requests+len(keys)>MAX_REQUESTS:raise ValueError('request cap reached')
        def observe(key):
            t,b=key;requested=c.timestamp(now())
            if requested<t-5*S:return (t,b,'not_due',False,None)
            if requested>=t:return (t,b,'missed_window',False,None)
            try:
                payload=get(_path(b));received=c.timestamp(now())
                return (t,b,'receipt',True,dict(feed='iex',path=_path(b),requested_at=requested,
                    received_at=received,quotes=payload.get('quotes') if isinstance(payload,dict) else None))
            except Exception as e:
                stop=getattr(e,'code',None) in (401,403,429) or getattr(e,'status_code',None) in (401,403,429)
                return (t,b,'access_or_throttle_stop' if stop else 'unavailable',True,None)
        with ThreadPoolExecutor(max_workers=3) as pool:
            results=list(pool.map(observe,keys))
        for t,b,status,called,r in results:
            self._requests+=int(called)
            if status=='receipt':self.record(t,b,r)
            else:self._finish(t,b,status)
            if status=='access_or_throttle_stop':self._halted=True
    def run_session(self,*,get,now,pause,parallelism=1):
        """Bounded clock; capture early and never shift a missed batch later.

        Default sequential transport is conservative. Optional two waves of
        at most three requests are diagnostic only. If batches cannot fit
        the 5-second window, record missed/late, never widen the time limit.
        """
        if type(parallelism) is not int or parallelism not in (1,3):
            raise ValueError('parallelism outside fixed research choices')
        for t in self.anchors:
            pending=[b for b in self.batches if (t,b) not in self._attempts]
            if not pending:continue
            if not self._halted:
                target=t-5*S;current=c.timestamp(now())
                if current<target:
                    delay=(target-current).total_seconds()
                    if delay>390*60:raise ValueError('too early')
                    pause(delay)
                    if c.timestamp(now())<target:raise ValueError('clock did not advance')
            if parallelism==1:
                for b in pending:self.capture(t,b,get=get,now=now)
            else:
                for i in range(0,len(pending),3):self.capture_wave(t,pending[i:i+3],get=get,now=now)
        return self.coverage()
    def band(self,anchor,s):
        t=c.timestamp(anchor)
        if t not in self.anchors or s not in self._symbolset:raise ValueError('foreign anchor/symbol')
        return self._book.get(t,{}).get(s,('unobserved',None))[1]
    def signs(self,decision):
        d=c.timestamp(decision)
        if d not in self.decisions:raise ValueError('foreign decision')
        first=self._book.get(d-15*M,{});last=self._book.get(d,{})
        return {s:breadth.separated(first.get(s,('',None))[1],last.get(s,('',None))[1])
                for s in self.names+BENCHMARKS}
    def coverage(self):
        status=Counter(v[0] for rows in self._book.values() for v in rows.values())
        expected=len(self.anchors)*(len(self.names)+len(BENCHMARKS))
        status['unobserved']=expected-sum(status.values())
        return dict(version=VERSION,planned_decisions=len(self.decisions),planned_anchors=len(self.anchors),
                    batches_per_anchor=len(self.batches),planned_requests=len(self.anchors)*len(self.batches),
                    recorded_batches=len(self._attempts),injected_requests=self._requests,
                    endpoint_status=dict(status),orders_submitted=0,raw_values_retained=False)

def _breadth(signs,targets):
    names=set(signs)
    if not set(targets)<=names:raise ValueError('foreign target')
    total=breadth.totals(names,signs);n,obs,adv=total
    need=max(5,ceil(.75*(n-1)))
    groups=Counter();thresholds={str(k):Counter() for k in breadth.THRESHOLDS}
    for s in targets:
        n1,o,a=breadth.counts(names,signs,s,total)
        gate=o>=need
        groups.update(targets=1,gate_pass=int(gate),gate_fail=int(not gate),observed_peer_pairs=o)
        for k in breadth.THRESHOLDS:
            state=breadth.classify(n1,o,a,k)
            thresholds[str(k)]['identified_'+state]+=1
            thresholds[str(k)]['gate_and_'+state if gate else 'gate_failed']+=1
    return dict(full_market_symbols=n,full_market_observed=obs,full_market_advancing=adv,
                required_other_peers=need,additional_distinct_for_all_targets=max(0,need+1-obs),
                target_counts=dict(groups),thresholds={k:dict(v) for k,v in thresholds.items()})

def proxy_flip_stress(original,hybrid,targets):
    """Worst-case breadth under a fixed proxy-direction error budget.

    Known added directions can be wrong relative to trade-based breadth.
    Treat all still-missing symbols adversarially and allow up to a fixed
    percentage of recovered directions to flip. Stress is a scenario, not
    an estimated or guaranteed error rate. 100% excludes all evidence of
    proxy directions; original IEX direction is not guaranteed SIP truth.
    """
    names=set(original)
    if set(hybrid)!=names or not set(targets)<=names or any(
        v is not None and (type(v) is not int or v not in (-1,0,1))
        for rows in (original,hybrid) for v in rows.values()):
        raise ValueError('invalid stress roster/directions')
    if any(v is not None and hybrid[s]!=v for s,v in original.items()):
        raise ValueError('original direction changed')
    n,o,a=breadth.totals(names,hybrid)
    recovered={s for s in names if original[s] is None and hybrid[s] is not None}
    rec_up=sum(hybrid[s]==1 for s in recovered)
    result={str(p):{str(k):Counter() for k in breadth.THRESHOLDS} for p in (0,5,10,20,100)}
    for s in targets:
        n1,o1,a1=breadth.counts(names,hybrid,s,(n,o,a))
        r=len(recovered)-int(s in recovered)
        up=rec_up-int(s in recovered and hybrid[s]==1)
        gate=o1>=max(5,ceil(.75*n1))
        for p,by in result.items():
            errors=(int(p)*r+99)//100
            lower=a1-min(errors,up)
            upper=a1+(n1-o1)+min(errors,r-up)
            for k in breadth.THRESHOLDS:
                state='pass' if 100*lower>=k*n1 else 'fail' if 100*upper<k*n1 else 'unknown'
                by[str(k)][state if gate else 'gate_failed']+=1
    return {p:{k:dict(v) for k,v in by.items()} for p,by in result.items()}

def quote_only(snapshot,clock,decision):
    """Causal quote receipt context ONLY. Cohort never replaces denominator."""
    if c.snapshot_id(snapshot)!=clock.snapshot_id:raise ValueError('snapshot mismatch')
    signs=clock.signs(decision)
    stocks={s:signs[s] for s in clock.names}
    return dict(version=VERSION,decision=c.timestamp(decision).isoformat(),quote_only=True,
                universe=_breadth(stocks,clock.names),quality_cohort=_breadth(stocks,cohort.rank(snapshot)),
                benchmark_direction_known=sum(signs[s] is not None for s in BENCHMARKS),
                dia_direction_known=signs['DIA'] is not None,execution_admitted=False,orders_submitted=0)

def research_boundary(snapshot,minute,native,clock,decision,*,reference=None):
    """Retrospective bar-event comparison with actual quote-time receipts.

    Preserve original exact direction, otherwise union conservative native
    range with strict quote band, abstaining on conflicts. Actual bar receipt
    timestamps not available: never present a hybrid result as a live pass.
    Other benchmark, stock 22m, native and prior support remain unchanged.
    Only aggregate conditional headroom; no candidate, P&L or execution.
    """
    d=c.timestamp(decision)
    if c.snapshot_id(snapshot)!=clock.snapshot_id or d not in clock.decisions:raise ValueError('snapshot or decision')
    names=set(clock.names);expected=names|set(BENCHMARKS)
    if set(minute)!=expected or set(native)!=expected:raise ValueError('wrong population')
    start=c.timestamp(snapshot['window']['open'])
    for rows,step in ((minute,M),(native,5*M)):
        if any(t<start or t+step>d or (t-start)%step for v in rows.values() for t in v):
            raise ValueError('non-as-of bar')
    a=c.at_decision(snapshot,minute,native,{},d,'iex',d-M)
    exact={};ranges={};mixed={};conflicts=0
    qsigns=clock.signs(d)
    for s in names:
        first,last=minute[s].get(d-16*M),minute[s].get(d-M)
        fn,ln=native[s].get(d-20*M),native[s].get(d-5*M)
        original,_,derived,why=breadth.range_direction(first,last,fn,ln)
        exact[s]=original;ranges[s]=derived
        _,qb=breadth.quote_hybrid(first,last,clock.band(d-15*M,s),clock.band(d,s))
        conflicts+=int(original is None and derived is not None and qb is not None and derived!=qb)
        alternative=original if original is not None else None if why in ('native_conflict','invalid_minute') else breadth.union_direction(derived,qb)
        # Compare strict endpoint complement only when a native-only anchor
        # and a quote-only anchor together provide a separated interval.
        if alternative is None and why=='native_unavailable' and derived is None and qb is None:
            low,ls=breadth.endpoint_hull(first,fn,clock.band(d-15*M,s))
            high,hs=breadth.endpoint_hull(last,ln,clock.band(d,s))
            if ((ls=='quote_only' and hs in ('native_only','hull')) or
                (hs=='quote_only' and ls in ('native_only','hull'))):
                alternative=breadth.separated(low,high)
        mixed[s]=alternative
    other_ok=not any(a['benchmark_missing'][s] for s in BENCHMARKS if s!='DIA')
    exact_benchmark=other_ok and not a['benchmark_missing']['DIA']
    hybrid_benchmark=other_ok and (exact_benchmark or qsigns['DIA'] is not None)
    total0=breadth.totals(names,exact);total1=breadth.totals(names,mixed)
    # Post-decision reference is never consulted in construction. Identity
    # and maturity checked before comparison; a missing reference stays null.
    if reference is not None:
        if (not isinstance(reference,dict) or reference.get('feed')!='sip' or
            reference.get('frozen_digest')!=clock.snapshot_id or
            c.timestamp(reference.get('decision'))!=d or
            c.timestamp(reference.get('published_at'))<d+15*M):
            raise ValueError('unmatched or immature reference')
        ref=reference.get('directions')
        if not isinstance(ref,dict) or set(ref)!=names or any(
            v is not None and (type(v) is not int or v not in (-1,0,1)) for v in ref.values()):
            raise ValueError('invalid reference directions')
        rt=breadth.totals(names,ref)
    groups={}
    for label,targets in (('universe',clock.names),('quality_cohort',cohort.rank(snapshot))):
        head=Counter()
        for s in targets:
            n,o0,_=breadth.counts(names,exact,s,total0);_,o1,adv=breadth.counts(names,mixed,s,total1)
            required=max(5,ceil(.75*n))
            fixed=set(a['rows'][s]['reasons'])-{'benchmark_gap','peer_coverage','quote_not_sampled'}
            if fixed:head['unrepaired_stock_input']+=1;continue
            prior_ok=exact_benchmark and o0>=required
            after_ok=hybrid_benchmark and o1>=required
            head.update(stock_inputs_complete=1,original_context_complete=int(prior_ok),
                        hybrid_context_complete=int(after_ok),new_context=int(after_ok and not prior_ok),
                        lost_context=int(prior_ok and not after_ok))
            if after_ok:
                head['hybrid_context_50pct_'+breadth.classify(n,o1,adv,50)]+=1
        groups[label]=dict(original=_breadth(exact,targets),native_range=_breadth(ranges,targets),
                           hybrid=_breadth(mixed,targets),headroom=dict(head),
                           proxy_error_stress=proxy_flip_stress(exact,mixed,targets))
        if reference is not None:
            quality=Counter();risk={str(k):Counter() for k in breadth.THRESHOLDS}
            for s in targets:
                if exact[s] is None and mixed[s] is not None:
                    quality['incremental_'+('unknown' if ref[s] is None else 'agree' if ref[s]==mixed[s] else 'disagree')]+=1
                n,o,adv=breadth.counts(names,mixed,s,total1);_,ro,ra=breadth.counts(names,ref,s,rt)
                for k in breadth.THRESHOLDS:
                    observed=breadth.classify(n,o,adv,k) if o>=max(5,ceil(.75*n)) else 'unknown'
                    truth=breadth.classify(n,ro,ra,k)
                    risk[str(k)][breadth.risk_cell(truth,observed)]+=1
            groups[label]['reference_quality']=dict(quality)
            groups[label]['reference_risk']={k:dict(v) for k,v in risk.items()}
        else:
            groups[label]['reference_quality']=None
            groups[label]['reference_risk']=None
    return dict(version=VERSION,decision=d.isoformat(),bar_receipt_proven=False,
                conflict_abstentions=conflicts,other_benchmarks_complete=other_ok,
                exact_benchmark_complete=exact_benchmark,hybrid_benchmark_complete=hybrid_benchmark,
                groups=groups,execution_admitted=False,orders_submitted=0)


def archive_feasibility(report,frozen,published):
    """Revalidate real prior aggregate and bound historical quote-clock capacity.

    Historical quote event freshness is NOT proof of a predecision receipt.
    A strict two-quote directional pair must be within the both-fresh set;
    per-boundary upper bound comes from validated temporal detail. Compare
    native/quote hybrids separately; no assumed trade qualification.
    """
    from bot2_peer_market_review import review
    v=review(report,frozen,published)
    if v['status']!='measured' or v['temporal_quote_detail'] is None:
        return dict(version=VERSION,status='unavailable',session=report.get('session'))
    n=len(frozen['volumes']);need=max(5,ceil(.75*(n-1)))+1
    q=v['quote_pair_support'];detail=v['temporal_quote_detail'];groups={}
    for label in ('universe','quality_cohort'):
        b=q[label];keys=('expected_pairs','both_fresh','one_fresh','neither_fresh','band_abstain',
                         'band_sip_agree','band_sip_disagree','band_sip_unknown')
        values={k:sum(p.get(k,0) for p in b.values()) for k in keys}
        if sum(r['all']['both_fresh'] for r in detail[label])!=values['both_fresh']:
            raise ValueError('paired freshness does not reconcile')
        separated=values['band_sip_agree']+values['band_sip_disagree']+values['band_sip_unknown']
        if separated+values['band_abstain']!=values['both_fresh']:
            raise ValueError('strict pair partition')
        candidates={}
        for method in ('original_minute','hybrid_range','quote_band_hybrid','range_or_quote_band','range_and_quote_band'):
            row=v['sampled'][label][method];d=row['distinct'];cv=row['coverage']
            candidates[method]=dict(observed=d['observed'],expected=d['expected'],
                recovered=d.get('recovered_proxy',0),agreement=d.get('recovered_ref_agree',0),
                disagreement=d.get('recovered_ref_disagree',0),reference_unknown=d.get('recovered_ref_unknown',0),
                gate_pass=cv['target_gate_pass'],all_targets_gate_boundaries=cv['all_targets_gate_pass_boundaries'],
                target_slots=cv['target_slots'],risk=row['risk'],joint_context=row['headroom'])
        groups[label]=dict(quote_pairs=values,strict_quote_direction=separated,methods=candidates)
    upper=[dict(time=r['time'],fresh_pair_upper=r['all']['both_fresh'],
                even_perfect_quote_only_shortfall=max(0,need-r['all']['both_fresh'])) for r in detail['universe']]
    return dict(version=VERSION,status='measured_historical',session=v['session'],capture_status=v['capture_status'],
                through=v['through'],sampled_boundaries=len(upper),required_for_all_targets=need,
                quote_only_pair_cap_by_boundary=upper,groups=groups,live_receipt_verified=False,
                execution_admitted=False,orders_submitted=0)
