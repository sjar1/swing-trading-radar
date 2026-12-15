"""Manual runner for one Bot 2 Alpaca PAPER pilot action.

The invoking workflow must authenticate the owner's approval, read fresh
preflight evidence, and supply the restricted Bot 2 connection factory.
There is no automatic dispatch or retry.
"""
from zoneinfo import ZoneInfo

from intraday_flatten_controller import read_pilot_exit_plan
from intraday_single_order_db_adapter import DurablePilotAdapter
from intraday_single_order_lifecycle import (
    LifecycleBlocked,
    reconcile_supervised_entry,
    run_supervised_entry,
    run_supervised_exit,
)
from intraday_single_order_transport import PaperPilotBroker


def run_manual_paper_action(*, mode, account_id, credentials, connection_factory,
                            now, request, approval=None, preflight=None,
                            broker_writes_enabled=False, supervised_early_exit=False):
    """Dispatch an exact entry, exit, or entry reconciliation action."""
    if mode not in ("entry", "exit", "reconcile_entry"):
        raise LifecycleBlocked("invalid_manual_paper_action")
    if mode != "reconcile_entry" and broker_writes_enabled is not True:
        raise LifecycleBlocked("manual_paper_broker_writes_disabled")
    if not isinstance(request, dict) or now.utcoffset() is None:
        raise LifecycleBlocked("invalid_manual_paper_request")

    day = now.astimezone(ZoneInfo("America/New_York")).date()
    client = "intraday-pilot-" + day.isoformat()
    client_field = "entry_client_order_id" if mode == "exit" else "client_order_id"
    requested_client = request.get(client_field)
    if day.isoformat() == "2026-12-15" and requested_client in (client + "-retest", client + "-wide"):
        client = requested_client
    if requested_client != client:
        raise LifecycleBlocked("manual_pilot_session_id_mismatch")

    broker = PaperPilotBroker(
        key=credentials["key"], secret=credentials["secret"], bound_account=account_id,
        allow_writes=mode != "reconcile_entry" and broker_writes_enabled is True,
    )
    ledger = DurablePilotAdapter(
        connection_factory, day,
        fetch_paper_account=lambda: broker.get("/v2/account"),
        fetch_paper_order=broker.get_order, allow_durable_writes=True,
    )
    if mode == "reconcile_entry":
        return reconcile_supervised_entry(
            payload=request, account_id=account_id, ledger=ledger, broker=broker,
        )
    if not isinstance(approval, dict) or approval.get("account_id") != account_id:
        raise LifecycleBlocked("manual_pilot_approval_account_mismatch")
    if mode == "entry":
        return run_supervised_entry(
            payload=request, approval=approval, preflight=preflight,
            now=now, ledger=ledger, broker=broker,
        )
    return run_supervised_exit(
        entry_client_order_id=client, action=request.get("action"),
        approval=approval, account_id=account_id, now=now,
        read_exit_plan=lambda entry: read_pilot_exit_plan(
            connection_factory=connection_factory, paper_get=broker.get,
            client_order_id=entry, now=now, supervised_early_exit=supervised_early_exit,
        ),
        ledger=ledger, broker=broker,
    )
