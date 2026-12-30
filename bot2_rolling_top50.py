"""Bot 2 rolling 500 -> 50 monitoring challenger. Offline/shadow only.

Exactly one causal quote observation per five-minute anchor, reused after
15 minutes. Same-provider relative strength against SPY, IEX conservative
bid/ask interval first; Moomoo regular-price context only as reserve.
Prior eligibility unchanged; no trade admission, live transport, credentials,
subscription changes, delayed SIP inputs, or changes to fixed holdout.
"""
from collections import Counter
from copy import deepcopy
from math import isfinite
from bot2_data_confidence import timestamp
from bot2_ranked_data_challenger import freeze,digest
from bot2_monitoring_ladder import plan as fixed_plan
from bot2_dia_quote_clock import plan as clock_plan
from bot2_joint_context_pilot import _mm,_iex,QAGE,M
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import separated,totals,counts,classify,THRESHOLDS
from bot2_crossfeed_asof import _dt,_index,_at
from bot2_target_watermark import _support,MODES

VERSION='rolling_top50_v1'
TARGET=50


def _fresh(book,s):
    row=book.get(s)
    return row[1] if row and 0<row[0]<=QAGE else None


def _ixpair(first,last,s):
    a,b=_fresh(first,s),_fresh(last,s)
    sign=separated(a,b)
    if sign is None:return None
    # Conservative return bounds: last bid/first ask and last ask/first bid.
    lo,hi=b[0]/a[1]-1,b[1]/a[0]-1
    spread=b[1]/b[0]-1
    if not all(map(isfinite,(lo,hi,spread))):return None
    return sign,lo,hi,spread


def _mmpair(first,last,s):
    a,b=_fresh(first,s),_fresh(last,s)
    if a is None or b is None:return None
    r=b/a-1
    if not isfinite(r):return None
    return (b>a)-(b<a),r


def _conflict(i,m):
    return i is not None and m is not None and i[0]!=m[0]


class RollingTop50:
    """Causal offline state machine. Authentication is caller responsibility.

    One record per actual planned anchor; missing anchors remain absent.
    A later arrival cannot rewrite an earlier observation. Refresh at the
    existing exact five-minute decision cutoffs, never after a later anchor.
    Records and selected identities stay in memory; digest/count auditing
    needs no raw market data retention. No default live transport.
    """
    def __init__(self,snapshot,published,prior_dates):
        self.p=freeze(snapshot,published,prior_dates)
        self.decisions,self.anchors=clock_plan(snapshot)
        if not self.decisions:raise ValueError('empty regular decision clock')
        self.o,self.c,self.end=map(timestamp,(self.p['opening'],self.p['closing'],snapshot['window']['entry_end']))
        self.roster=tuple(self.p['ranked'])
        self.eligible=frozenset(self.p['eligible'])
        self.rank={s:i for i,s in enumerate(self.roster)}
        self.fixed50=tuple(fixed_plan(snapshot,published,prior_dates)['tiers']['50']['names'])
        self._observed={}
        self._last_anchor=None
        self._last_refresh=None
        self._last=None
        self._last_context=None
        self._selected=self.fixed50
        self._refreshed=set()

    def budget(self):
        """Nominal proposal only, no actual provider quota or entitlement claim."""
        return dict(full_context_stocks=500,refreshes=len(self.decisions),anchors=len(self.anchors),
            max_iex_context_gets=6*len(self.anchors),max_moomoo_context_posts=2*len(self.anchors),
            desired_detailed_stocks=TARGET,benchmarks=len(BENCHMARKS),
            nominal_minute_and_book_units=2*(TARGET+len(BENCHMARKS)),
            subscription_authorized=False,network_calls=0,orders_submitted=0)

    def record(self,anchor,moomoo=None,iex=None):
        """Consume one planned anchor even if its receipts are invalid/missing.

        Each adapter validates real pre-anchor receipt timestamps, exact
        batch identities, source, event freshness, and schema. A missing batch
        never becomes a frozen price or an inferred directional observation.
        """
        d=timestamp(anchor)
        if d not in self.anchors or self._last_anchor is not None and d<=self._last_anchor:
            raise ValueError('unplanned, duplicate or out-of-order anchor')
        if self._last_refresh is not None and d<=self._last_refresh:
            raise ValueError('cannot insert evidence after refresh')
        self._last_anchor=d
        self._observed[d]=({}, {})
        mm=_mm({} if moomoo is None else moomoo,self.p,d,d)
        ix,_=_iex({} if iex is None else iex,self.p,d,d)
        self._observed[d]=(mm,ix)

    def refresh(self,decision):
        """Exactly recompute monitoring selection, not original entry gates."""
        d=timestamp(decision)
        if (d not in self.decisions or d in self._refreshed or
            self._last_refresh is not None and d<=self._last_refresh or
            self._last_anchor is not None and self._last_anchor>d):
            raise ValueError('unplanned, duplicate or retrospective refresh')
        ml,il=self._observed.get(d-15*M,({},{}));mr,ir=self._observed.get(d,({},{}))
        ip={s:_ixpair(il,ir,s) for s in self.roster+BENCHMARKS}
        mp={s:_mmpair(ml,mr,s) for s in self.roster+BENCHMARKS}
        ib,mb=ip['SPY'],mp['SPY'];benchmark_conflict=_conflict(ib,mb)
        directions={s:None if _conflict(ip[s],mp[s]) else ip[s][0] if ip[s] is not None else mp[s][0] if mp[s] is not None else None
                    for s in self.roster+BENCHMARKS}
        reason={};qualified=[];previous=set(self._selected)
        for s in self.roster:
            i,m=ip[s],mp[s]
            if s not in self.eligible:reason[s]='prior_ineligible';continue
            if _conflict(i,m):reason[s]='provider_conflict';continue
            if benchmark_conflict:reason[s]='benchmark_conflict';continue
            # IEX bounded relative strength, then Moomoo-only reserve. No
            # price/volume merging, no comparison of incomparable magnitudes.
            if i is not None and ib is not None:
                relative=i[1]-ib[2]
                if not isfinite(relative):reason[s]='invalid_strength';continue
                reason[s]='iex_rankable'
                key=(0,-relative,i[3],s not in previous,self.rank[s])
            elif m is not None and mb is not None:
                relative=m[1]-mb[1]
                if not isfinite(relative):reason[s]='invalid_strength';continue
                reason[s]='moomoo_context_rankable'
                key=(1,-relative,0,s not in previous,self.rank[s])
            else:reason[s]='unavailable_pair_or_spy';continue
            qualified.append((key,s))
        ranked=tuple(s for _,s in sorted(qualified));selected=ranked[:TARGET]
        new=tuple(s for s in selected if s not in previous);removed=tuple(s for s in self._selected if s not in selected)
        n=sum(directions[s] is not None for s in self.roster)
        benchmark_known=sum(directions[s] is not None for s in BENCHMARKS)
        fixed_rankable=len(set(self.fixed50)&set(ranked))
        # Only actual selected names are considered. Never fill missing
        # rankable slots with stale prices or force 50 candidates.
        state=dict(version=VERSION,session=self.p['session'],snapshot_id=self.p['snapshot_id'],
            cutoff=d.isoformat(),expires_at=min(d+5*M,self.end).isoformat(),
            status='context_ranked' if selected else 'context_unavailable',
            full_universe=500,prior_eligible=len(self.eligible),target=TARGET,
            selected_count=len(selected),shortfall=TARGET-len(selected),
            selected=selected,selected_sha256=digest(selected),added=new,removed=removed,
            rankable_count=len(ranked),rankable_by_reason=dict(Counter(reason.values())),
            selected_source_counts=dict(Counter(reason[s] for s in selected)),
            full_market_paired=n,benchmark_context_directions=benchmark_known,
            required_other_peers=375,peer_gate_pass_selected=sum(n-int(directions[s] is not None)>=375 for s in selected),
            fixed50_rankable=fixed_rankable,overlap_fixed50=len(set(selected)&set(self.fixed50)),
            fixed50_sha256=digest(self.fixed50),original26_sha256=digest(self.p['original_cohort']),
            skipped_refreshes=sum(x<d and x not in self._refreshed for x in self.decisions),
            newly_promoted_requires_verified_history=len(new),
            actual_technical_readiness_verified=False,prior_RVOL_verified=False,
            execution_admitted=False,network_calls=0,orders_submitted=0)
        self._last_refresh=d;self._refreshed.add(d);self._selected=selected;self._last=state
        self._last_context=(directions,frozenset(s for s in self.roster if _fresh(ir,s) is not None))
        # Only preserve quote context for the next reusable anchors, not the
        # session's raw provider responses or a replayable receipt archive.
        self._observed={k:v for k,v in self._observed.items() if k>d-15*M}
        return deepcopy(state)

    def current(self,at):
        """Current list expires at next refresh or original entry cutoff."""
        t=timestamp(at)
        if self._last_refresh is not None and t<self._last_refresh:raise ValueError('cannot backdate current list')
        if self._last is None and timestamp(self.p['selection_published'])<=t<self.decisions[0]:
            return dict(status='prior_only_warmup',selected=self.fixed50,selected_count=len(self.fixed50),
                rankable_count=None,shortfall=TARGET-len(self.fixed50),execution_admitted=False)
        if self._last is None or not self._last_refresh<=t<timestamp(self._last['expires_at']):
            return dict(status='refresh_missing_or_expired',selected=(),selected_count=0,shortfall=TARGET,execution_admitted=False)
        return deepcopy(self._last)

    def target_history(self,decision,records):
        """Same-cutoff minute shape audit for dynamic and fixed50 comparators.

        Late/backfilled data cannot satisfy a past decision. A promoted stock
        with missing history is monitored, not technically ready. Distinct
        provider and bar-label hypotheses; no merging or RVOL claim.
        """
        d=timestamp(decision)
        if self._last_refresh!=d:raise ValueError('audit exact latest refresh only')
        targets=set(self._selected)|set(self.fixed50)|set(self.p['original_cohort'])
        if records is None:return dict(status='target_receipts_unavailable',groups=None,execution_admitted=False)
        if not isinstance(records,(list,tuple)) or len(records)>100*390*12 or any(
            not isinstance(r,dict) or r.get('symbol') not in targets or r.get('source') not in ('iex','moomoo_cur_kline')
            for r in records):raise ValueError('foreign or unbounded target data')
        rows=[dict(r,source='moomoo_kline') if r['source']=='moomoo_cur_kline' else r for r in records]
        o,c,a=map(_dt,(self.o,self.c,d))
        idx,timing=_index(rows,targets,o,c,a);groups={}
        end=a-M;n=int((end-o)//M)
        for source,mode in MODES:
            internal='moomoo_kline' if source=='moomoo_cur_kline' else source
            eligible={s for s in targets if _support([_at(idx,internal,s,o+j*M,mode,a) for j in range(n)])['original_shape_inputs']}
            groups[source+'/'+mode]=dict(rolling_shape_count=len(eligible&set(self._selected)),
                rolling_expected=TARGET,fixed_shape_count=len(eligible&set(self.fixed50)),fixed_expected=TARGET,
                promoted_shape_count=len(eligible&set(self._last['added'])),promoted_count=len(self._last['added']),
                original26_shape_count=len(eligible&set(self.p['original_cohort'])),original26_expected=26,
                joint=self._joint_shape(eligible))
        return dict(status='shape_diagnostic_only',feature_age_seconds=60,groups=groups,timing=timing,
                    prior_RVOL_verified=False,native_confirmation_verified=False,execution_quote_verified=False,
                    execution_admitted=False,orders_submitted=0,network_calls=0)


    def _joint_shape(self,shape):
        """Exact same-stock joint input funnel. No native/RVOL/execution claim.

        No pooling of minute/quote support from different symbols, and the
        full 499 other peers remain the denominator even in the rolling arm.
        """
        signs,fresh=self._last_context
        total=totals(self.roster,signs)
        benchmarks=all(signs[s] is not None for s in BENCHMARKS)
        out={}
        groups={'rolling50':(self._selected,TARGET),'fixed50':(self.fixed50,TARGET),
                'original26':(self.p['original_cohort'],26),
                'promoted':(self._last['added'],len(self._last['added']))}
        for label,(names,expected) in groups.items():
            success=Counter(dict(shape=0,shape_fresh_context_quote=0,own_direction=0,
                four_benchmarks=0,peer_coverage=0))
            blocked=Counter(dict(roster_shortfall=expected-len(names),missing_shape=0,
                missing_context_quote=0,missing_own_direction=0,missing_benchmark=0,
                missing_peers=0,joint_context_only=0))
            breadth={str(k):Counter(dict(pass_count=0,fail_count=0,unknown_count=0)) for k in THRESHOLDS}
            for s in names:
                if s not in shape:blocked['missing_shape']+=1;continue
                success['shape']+=1
                if s not in fresh:blocked['missing_context_quote']+=1;continue
                success['shape_fresh_context_quote']+=1
                if signs[s] is None:blocked['missing_own_direction']+=1;continue
                success['own_direction']+=1
                if not benchmarks:blocked['missing_benchmark']+=1;continue
                success['four_benchmarks']+=1
                peers,observed,up=counts(self.roster,signs,s,total)
                if observed<375:blocked['missing_peers']+=1;continue
                success['peer_coverage']+=1;blocked['joint_context_only']+=1
                for k in THRESHOLDS:breadth[str(k)][classify(peers,observed,up,k)+'_count']+=1
            if sum(blocked.values())!=expected:raise AssertionError('target denominator')
            out[label]=dict(expected=expected,selected=len(names),stages=dict(success),
                first_block=dict(blocked),conditional_breadth={k:dict(v) for k,v in breadth.items()},
                required_other_peers=375,execution_admitted=False)
        return out
