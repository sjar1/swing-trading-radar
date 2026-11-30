"""Observed PAPER order -> durable transition in ISOLATED TEST schemas only.

Production acknowledgment writes remain disabled pending complete execution
and exit certification. Never submits, cancels or closes Alpaca orders.
"""
import re
from intraday_verified_order_observation import verify,ObservationBlocked
from intraday_durable_ack import transition,TransitionBlocked

class ReconciliationBlocked(RuntimeError):
    pass

TEST_SCHEMA=re.compile(r"^intraday_test_[a-f0-9]{16}$")
STATES={"pending_new":"submitted","new":"accepted","accepted":"accepted",
        "partially_filled":"partially_filled","filled":"filled",
        "canceled":"canceled","rejected":"rejected","expired":"expired"}

def reconcile_isolated(*,conn,schema,client_order_id,transport_ack,broker_order,
                       account_verified,broker_base="https://paper-api.alpaca.markets"):
    if not isinstance(schema,str) or not TEST_SCHEMA.fullmatch(schema):
        raise ReconciliationBlocked("production_ack_write_disabled")
    try:
        evidence=verify(client_order_id=client_order_id,transport_ack=transport_ack,
            broker_order=broker_order,account_verified=account_verified,
            broker_base=broker_base)
        state=STATES[evidence["broker_status"]]
        result=transition(conn,client_order_id,state,
            broker_order_id=evidence["broker_order_id"],
            broker_status=evidence["broker_status"],schema=schema)
    except (ObservationBlocked,TransitionBlocked,KeyError) as exc:
        raise ReconciliationBlocked("observation_or_durable_transition_blocked") from exc
    except Exception as exc:
        raise ReconciliationBlocked("ack_commit_ambiguous_reconcile_no_retry") from exc
    return {"state":result["state"],"client_order_id":client_order_id,
            "retry_submission":False,"execution_enabled":False,"broker_writes":0}
