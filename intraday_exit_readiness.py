"""Fail-closed PAPER exit readiness assessment; never sends broker requests.

A protective bracket is not proof that a position can be flattened. The
assessment requires complete fill history, exact ownership and no uncertain
orders before it can certify a *plan* (not an executable controller).
"""
from intraday_fill_attribution import attribute_positions,AttributionBlocked
from intraday_order_ownership import verify_order_ownership,OwnershipBlocked

class ExitReadinessBlocked(RuntimeError):
    pass

def assess(*,positions,open_orders,intents,fills,account_verified,
           fills_complete,broker_snapshot_complete):
    if account_verified is not True or fills_complete is not True or broker_snapshot_complete is not True:
        raise ExitReadinessBlocked("incomplete_account_or_broker_evidence")
    try:
        ownership=verify_order_ownership(open_orders,intents)
        attribution=attribute_positions(positions,fills,intents,
            fills_complete=True,dedicated_account=True)
    except (AttributionBlocked,OwnershipBlocked,ValueError,TypeError,KeyError) as exc:
        raise ExitReadinessBlocked("unverified_position_or_order_ownership") from exc
    except Exception as exc:
        raise ExitReadinessBlocked("ownership_verification_failed") from exc
    if not isinstance(ownership,dict) or ownership.get("verified") is not True:
        raise ExitReadinessBlocked("unverified_open_orders")
    if attribution.get("verified") is not True:
        raise ExitReadinessBlocked("unverified_positions")
    return {"read_only_certified":True,"position_quantities":attribution["positions"],
            "execution_enabled":False,"cancel_requests_sent":0,
            "close_requests_sent":0,"flatten_executor_verified":False}
