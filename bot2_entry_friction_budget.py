"""Offline economic headroom diagnostic for a deferred long entry.

No new reward/risk, target, stop, size or dollar threshold; values are
caller-supplied existing validated constraints. Counterfactual target/stop
budget only, not expected return, executable fill, or permission. Never changes
the original quote/data/risk guards, portfolio allocation or fixed holdout.
"""
from fractions import Fraction
from bot2_expanded_close import COSTS


def _int(x,lo=0):
    return type(x) is int and x>=lo


def _ceil_div(n,d):
    return -(-n//d)


def analyze(*,entry,stop,target,qty,base_round_trip_cents,minimum_profit_cents,
            maximum_risk_cents,maximum_notional_cents,maximum_entry_cents,
            minimum_reward_risk_numerator,minimum_reward_risk_denominator):
    """All currency integers in US cents; baseline is round-trip/share.

    Existing absolute entry price, risk, notional, target-profit and reward/risk
    limits remain fixed. Costs are applied exactly once under each extra
    round-trip sensitivity. The caller must separately verify all guards.
    """
    if not all(_int(x,1) for x in (entry,stop,target,qty,maximum_risk_cents,
                                  maximum_notional_cents,maximum_entry_cents,
                                  minimum_reward_risk_numerator,minimum_reward_risk_denominator)):
        raise ValueError('invalid positive price/quantity/constraint')
    if not _int(base_round_trip_cents) or not _int(minimum_profit_cents) or not stop<entry<target:
        raise ValueError('invalid cost or long bracket')
    p,q=minimum_reward_risk_numerator,minimum_reward_risk_denominator
    rows={}
    for extra in COSTS:
        cost=base_round_trip_cents+extra
        # For integer E, q*(T-E-K) >= p*(E-S+K).
        # Therefore E <= floor((q*T+p*S)/(q+p)) - K.
        caps=dict(original_entry_limit=maximum_entry_cents,
                  reward_risk=(q*target+p*stop)//(q+p)-cost,
                  risk=stop+maximum_risk_cents//qty-cost,
                  notional=maximum_notional_cents//qty,
                  target_net=target-cost-_ceil_div(minimum_profit_cents,qty),
                  below_target=target-1)
        cap=min(caps.values())
        feasible=cap>=stop+1
        win=qty*(target-entry-cost);loss=qty*(entry-stop+cost)
        rows[str(extra)]=dict(max_entry_cents=cap if feasible else None,reachable=feasible,
            observed_entry_headroom_cents=cap-entry if feasible else None,
            within_economic_constraints=feasible and entry<=cap,
            binding_constraints=sorted(k for k,v in caps.items() if v==cap),
            hypothetical_net_if_target_cents=win,hypothetical_loss_if_stop_cents=loss,
            binary_target_stop_break_even_hit_rate=float(Fraction(loss,win+loss)) if win>0 else None,
            additional_round_trip_cents=extra)
    return dict(schema='bot2_entry_friction_budget_v1',scenarios=rows,
                primary_extra_cost_cents=2,diagnostic_only=True,execution_admitted=False,
                orders_submitted=0,
                caveat='Potential target/stop economics; timed exits, price gaps, variable costs, fills and nonprice risk guards not represented. Break-even hit rate is algebra, not a forecast.')


def compare_entries(original,deferred):
    """Same bracket/qty/current constraints, different actual replay entry quotes.

    Both dictionaries must represent independently guard-checked quotes; this
    function does not determine quote freshness or permission. Do not re-size
    to manufacture an improvement; any altered plan requires independent replay.
    """
    if not isinstance(original,dict) or not isinstance(deferred,dict):
        raise ValueError('two matched entry inputs required')
    if set(original)!=set(deferred) or any(original[k]!=deferred[k] for k in original if k!='entry'):
        raise ValueError('fixed bracket, size and constraint comparison required')
    b=analyze(**original);t=analyze(**deferred)
    return dict(original=b,deferred=t,
                entry_price_change_cents=deferred['entry']-original['entry'],
                additional_entry_headroom_primary=(t['scenarios']['2']['observed_entry_headroom_cents']-
                    b['scenarios']['2']['observed_entry_headroom_cents']
                    if all(v['scenarios']['2']['reachable'] for v in (b,t)) else None),
                potential_stressed_target_net_change_cents=(t['scenarios']['2']['hypothetical_net_if_target_cents']-
                    b['scenarios']['2']['hypothetical_net_if_target_cents']),
                worsened_primary_viability=b['scenarios']['2']['within_economic_constraints'] and not t['scenarios']['2']['within_economic_constraints'],
                diagnostic_only=True,execution_admitted=False)
