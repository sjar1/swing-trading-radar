"""Read-only incremental same-cutoff target-bar opportunity audit.

Uses independently verified matched freshness receipt. Not a merged series;
later stability and SIP agreement are retrospective only. IEX quote price
freshness does not imply executable NBBO, complete technical history or trade.
"""
from bot2_moomoo_freshness_review import assess,GROUPS
from bot2_moomoo_freshness_pilot import DELAYS

def review(receipt):
    r=assess(receipt)
    out=dict(version='bot2_moomoo_fallback_joint_v1',session=r['session'],status=r['status'],
        decision_cutoff=r.get('decision_cutoff'),modes={},execution_admitted=False,
        same_session_only=True,late_reference_live_substitution=False)
    if not r.get('results'):return out
    for mode,h in r['results'].items():
        rows=h['symbols'];m={}
        for lag in DELAYS:
            k=str(lag);book={}
            for g,names in GROUPS.items():
                z=[rows[s] for s in names]
                b=dict(expected=len(z),iex_bar=0,iex_bar_and_fresh_quote=0,
                    stable_alternate_bar=0,both_bars=0,neither_bar=0,
                    alternate_only_bar=0,alternate_only_bar_and_fresh_quote=0,
                    alternate_only_quote_later_sip_agrees=0,
                    alternate_only_quote_later_sip_differs=0,
                    alternate_only_quote_later_sip_unknown=0)
                for v in z:
                    q=v['delays'][k];i=q['iex_minute_available'];a=q['later_stable_candidate'];fresh=q['quote_within_5s']
                    b['iex_bar']+=i;b['iex_bar_and_fresh_quote']+=i and fresh
                    b['stable_alternate_bar']+=a;b['both_bars']+=i and a;b['neither_bar']+=not i and not a
                    b['alternate_only_bar']+=a and not i
                    add=a and not i and fresh;b['alternate_only_bar_and_fresh_quote']+=add
                    if add:
                        ref=v['first_target_vs_mature_sip']
                        b['alternate_only_quote_later_sip_'+('agrees' if ref=='agree' else 'differs' if ref=='different' else 'unknown')]+=1
                if b['iex_bar']+b['alternate_only_bar']+b['neither_bar']!=len(z):raise AssertionError('nonexhaustive union')
                b['potential_union_bars']=b['iex_bar']+b['alternate_only_bar']
                b['potential_union_bar_quote']=b['iex_bar_and_fresh_quote']+b['alternate_only_bar_and_fresh_quote']
                b['retrospectively_confirmed_increment']=b['alternate_only_quote_later_sip_agrees']
                book[g]=b
            m[k]=dict(groups=book,all_four_target_bar_quote_opportunity=book['benchmarks']['potential_union_bar_quote']==4,
                original_four_target_bar_quote_opportunity=book['benchmarks']['iex_bar_and_fresh_quote']==4)
        out['modes'][mode]=m
    return out
