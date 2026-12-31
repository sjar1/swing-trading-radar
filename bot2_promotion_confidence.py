"""Separate rolling50 promotion and two-cutoff continuity research audit.

Same selector, same exact input intersection, no trading decision. Count
whether the SAME symbol and SAME source/label have verified joint context
inputs on two adjacent scheduled decisions. Missing receipts, removed names,
provider/label switching, and refresh gaps cannot carry confidence forward.
All identities and data are in memory only; returns aggregate counts.
"""
from collections import Counter
from bot2_data_confidence import timestamp
from bot2_rolling_top50 import RollingTop50, TARGET, M
from bot2_target_watermark import MODES, _support
from bot2_crossfeed_asof import _dt, _index, _at
from bot2_peer_breadth import totals, counts, classify, THRESHOLDS, CELLS, risk_cell
from bot2_joint_context_pilot import _sip
from bot2_moomoo_readonly import BENCHMARKS

VERSION='rolling50_promotion_continuity_v1'
LANES=tuple(s+'/'+m for s,m in MODES)


class PromotionAudit:
    """Require a complete chronological prefix of the original decision clock."""
    def __init__(self,engine):
        if not isinstance(engine, RollingTop50) or engine._last_refresh is not None:
            raise ValueError('start from fresh rolling engine')
        self.engine=engine
        self.index=0
        self.seen=set()
        self.previous=set()
        self.prior_ready={k:set() for k in LANES}
        self.rows=[]

    def observe(self,decision,target_records,*,reference=None,reference_audit_at=None):
        e=self.engine;d=timestamp(decision)
        if (self.index>=len(e.decisions) or e.decisions[self.index]!=d or
                e._last_refresh!=d):
            raise ValueError('exact next due refresh required')
        # This also rejects wrong/foreign symbols, malformed or excessive data.
        check=e.target_history(d,target_records)
        selected=set(e._selected)
        continuing=selected&self.previous
        new=selected-self.seen
        returning=selected&self.seen-self.previous
        warmup=new&set(e.fixed50) if self.index==0 else set()
        first=new-warmup
        categories={'warmup_first_refresh':warmup,'first_live_selection':first,
                    'returning_after_absence':returning,'continuous_selection':continuing}
        if sum(map(len,categories.values()))!=len(selected):
            raise AssertionError('selection partition')
        signs,fresh=e._last_context;market=totals(e.roster,signs)
        reference_status=None;refs=None;reference_market=None
        if reference_audit_at is not None:
            audit=timestamp(reference_audit_at)
            if not d<=audit<=e.c+M:raise ValueError('invalid maturity audit boundary')
            matured=audit>=d+20*M
            if reference is not None and (not matured or not isinstance(reference,(tuple,list)) or len(reference)!=2):
                raise ValueError('immature or unpaired reference')
            refs={s:None for s in e.roster+BENCHMARKS} if reference is None else _sip(reference,e.p,d,audit)
            reference_market=totals(e.roster,refs)
            reference_status='supplied_mature' if reference is not None else 'missing_mature' if matured else 'not_yet_mature'
        elif reference is not None:raise ValueError('reference audit time required')
        benchmark=all(signs[s] is not None for s in BENCHMARKS)
        available=check['groups'] is not None
        idx=None
        if available:
            targets=selected|set(e.fixed50)|set(e.p['original_cohort'])
            rows=[dict(r,source='moomoo_kline') if r['source']=='moomoo_cur_kline' else r for r in target_records]
            o,c,cut=map(_dt,(e.o,e.c,d))
            idx,_=_index(rows,targets,o,c,cut)
            n=int((cut-M-o)//M)
        lanes={};next_ready={}
        for source,mode in MODES:
            key=source+'/'+mode
            ready=set()
            if available:
                internal='moomoo_kline' if source=='moomoo_cur_kline' else source
                ready={s for s in selected if s in fresh and signs[s] is not None
                    and benchmark and counts(e.roster,signs,s,market)[1]>=375
                    and _support([_at(idx,internal,s,o+j*M,mode,cut)
                                  for j in range(n)])['original_shape_inputs']}
                if len(ready)!=check['groups'][key]['joint']['rolling50']['stages']['peer_coverage']:
                    raise AssertionError('same-target joint denominator differs')
            stable=ready&self.prior_ready[key]&continuing
            # Report both models side-by-side. Neither is an actual strategy.
            # Breadth only on exact joint observations, no missing-as-flat.
            def favorable(names):
                return {str(k):sum(classify(*counts(e.roster,signs,s,market),k)=='pass'
                                  for s in names) for k in THRESHOLDS}
            group_counts={label:dict(selected=len(names),
                    unavailable_receipts=len(names) if not available else 0,
                    missing_joint_inputs=len(names-ready) if available else 0,
                    joint_now=len(names&ready),
                    joint_two_consecutive=len(names&stable),
                    joint_now_only=len((names&ready)-stable))
                          for label,names in categories.items()}
            # For each lane, no evidence is credited to unknown inputs. A
            # fresh receipt with no qualifying shape clears continuity.
            lanes[key]=dict(target_expected=TARGET,roster_shortfall=TARGET-len(selected),
                selected=len(selected),target_receipts_supplied=available,
                joint_now=len(ready),joint_two_consecutive=len(stable),
                joint_now_only=len(ready-stable),groups=group_counts,
                favorable_breadth_now=favorable(ready),
                favorable_breadth_two_consecutive=favorable(stable))
            if refs is not None:
                # Only the predecision-locked sets are compared with reference.
                # Missing/immature references become unknown, not pass.
                def risk(names):
                    out={str(k):Counter({v:0 for v in CELLS}) for k in THRESHOLDS}
                    for s in names:
                        for k in THRESHOLDS:
                            proxy=classify(*counts(e.roster,signs,s,market),k)
                            truth=classify(*counts(e.roster,refs,s,reference_market),k)
                            out[str(k)][risk_cell(truth,proxy)]+=1
                    return {k:dict(v) for k,v in out.items()}
                lanes[key]['mature_reference_risk']={'joint_now':risk(ready),'joint_two_consecutive':risk(stable)}
            next_ready[key]=ready
        row=dict(cutoff=d.isoformat(),selected_count=len(selected),
                 selected_sha256=e._last['selected_sha256'],
                 removed_since_previous=len(self.previous-selected),
                 categories={k:len(v) for k,v in categories.items()},lanes=lanes)
        if reference_status is not None:row['reference_status']=reference_status
        self.previous=selected;self.seen.update(selected)
        self.prior_ready=next_ready;self.index+=1;self.rows.append(row)
        return row

    def summary(self):
        groups=Counter();lanes={}
        for key in LANES:
            acc=Counter({k:0 for k in ('expected','selected','roster_shortfall','joint_now',
                'joint_two_consecutive','joint_now_only','unavailable_target_slots','missing_joint_inputs')})
            category_acc={};breadth_now=Counter();breadth_stable=Counter();risk_acc={}
            for row in self.rows:
                x=row['lanes'][key]
                acc.update(expected=x['target_expected'],selected=x['selected'],
                    roster_shortfall=x['roster_shortfall'],joint_now=x['joint_now'],
                    joint_two_consecutive=x['joint_two_consecutive'],joint_now_only=x['joint_now_only'],
                    unavailable_target_slots=0 if x['target_receipts_supplied'] else x['selected'],
                    missing_joint_inputs=x['selected']-x['joint_now'] if x['target_receipts_supplied'] else 0)
                for k,v in x['groups'].items():category_acc.setdefault(k,Counter()).update(v)
                breadth_now.update(x['favorable_breadth_now'])
                breadth_stable.update(x['favorable_breadth_two_consecutive'])
                for arm,thresholds in x.get('mature_reference_risk',{}).items():
                    for k,cells in thresholds.items():
                        risk_acc.setdefault(arm,{}).setdefault(k,Counter()).update(cells)
            if acc['expected']!=acc['roster_shortfall']+acc['unavailable_target_slots']+acc['missing_joint_inputs']+acc['joint_now']:
                raise AssertionError('complete timing denominator')
            lanes[key]=dict(acc,groups={k:dict(v) for k,v in category_acc.items()},
                favorable_breadth_now=dict(breadth_now),favorable_breadth_two_consecutive=dict(breadth_stable))
            if risk_acc:lanes[key]['mature_reference_risk']={arm:{k:dict(v) for k,v in t.items()} for arm,t in risk_acc.items()}
        for row in self.rows:groups.update(row['categories'])
        return dict(version=VERSION,session=self.engine.p['session'],snapshot_id=self.engine.p['snapshot_id'],
            observed_due_slots=len(self.rows),categories=dict(groups),lanes=lanes,slots=self.rows,
            reference_status_counts=dict(Counter(row['reference_status'] for row in self.rows if 'reference_status' in row)),
            policy_comparison_only=True,selection_changed=False,actual_outcomes_available=False,
            prior_RVOL_verified=False,native_confirmation_verified=False,execution_quote_verified=False,
            execution_admitted=False,raw_values_retained=False,network_calls=0,orders_submitted=0)
