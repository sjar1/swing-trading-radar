"""Pure fail-closed durable exit recovery state machine.

This is a reducer for persisted exit events, not a broker executor.
No API calls, database writes, cancellation, or close submissions.
"""
class ExitRecoveryBlocked(RuntimeError):
    pass

STATES={"planned","cancel_unknown","cancel_confirmed","close_unknown","flat_verified","blocked"}
EVENTS={"cancel_requested","cancel_observed","close_requested","flat_observed","uncertain","block"}

def advance(*,state,event,open_orders,position_qty,account_verified,
            snapshot_complete,owned_orders_verified):
    from decimal import Decimal,InvalidOperation
    if state not in STATES or event not in EVENTS:
        raise ExitRecoveryBlocked("invalid_state_or_event")
    base={"execution_enabled":False,"broker_writes":0,"retry_cancel":False,
          "retry_close":False}
    if state in ("flat_verified","blocked"):
        return {**base,"state":state,"reason":"terminal_no_reentry"}
    if account_verified is not True or snapshot_complete is not True or owned_orders_verified is not True:
        return {**base,"state":"blocked","reason":"evidence_incomplete"}
    if not isinstance(open_orders,list) or any(not isinstance(x,str) or not x for x in open_orders) or len(open_orders)!=len(set(open_orders)):
        return {**base,"state":"blocked","reason":"open_orders_unverified"}
    try:
        q=Decimal(str(position_qty))
    except (InvalidOperation,TypeError,ValueError):
        return {**base,"state":"blocked","reason":"invalid_position"}
    if not q.is_finite() or q<0:
        return {**base,"state":"blocked","reason":"invalid_position"}
    if event in ("uncertain","block"):
        return {**base,"state":"blocked","reason":"ambiguous_broker_outcome"}
    if state=="planned" and event=="cancel_requested" and open_orders:
        return {**base,"state":"cancel_unknown","reason":"await_cancel_observation"}
    if state=="planned" and event=="cancel_observed" and not open_orders:
        return {**base,"state":"cancel_confirmed","reason":"orders_absent_snapshot"}
    if state=="cancel_unknown" and event=="cancel_observed" and not open_orders:
        return {**base,"state":"cancel_confirmed","reason":"orders_absent_snapshot"}
    if state=="cancel_confirmed" and event=="close_requested" and not open_orders and q>0:
        return {**base,"state":"close_unknown","reason":"await_close_observation"}
    if state=="close_unknown" and event=="flat_observed" and not open_orders and q==0:
        return {**base,"state":"flat_verified","reason":"flat_snapshot_observed"}
    return {**base,"state":"blocked","reason":"illegal_or_unverified_transition"}
