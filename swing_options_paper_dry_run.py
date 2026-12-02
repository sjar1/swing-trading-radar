"""Offline PAPER options execution dry-run gate. Never submits, cancels or replaces orders."""
from datetime import datetime, timezone, timedelta
from swing_options_paper_preflight import assess_paper_option_intent
from swing_options_paper_lifecycle import inspect_options_lifecycle

def evaluate_dry_run(intent, account, inventory, positions, orders, now, controls):
    """Combine policy and lifecycle evidence, conservatively reject unknown controls."""
    if not isinstance(controls, dict) or not isinstance(now, datetime) or now.tzinfo is None:
        return {"dry_run_eligible": False, "blockers": ["invalid_controls_or_time"],
                "orders_enabled": False, "execution_ready": False}
    blockers = []
    if controls.get("environment") != "paper":
        blockers.append("paper_environment_unverified")
    if controls.get("options_orders_enabled") is not False:
        blockers.append("options_kill_switch_not_off")
    if controls.get("stock_orders_unchanged") is not True:
        blockers.append("stock_workflow_isolation_unverified")
    if controls.get("paper_options_approval_verified") is not True:
        blockers.append("options_broker_approval_unverified")
    if controls.get("market_session_verified") is not True:
        blockers.append("options_market_session_unverified")
    if controls.get("exit_automation_verified") is not True:
        blockers.append("exit_automation_unverified")
    if controls.get("idempotency_verified") is not True:
        blockers.append("idempotency_unverified")
    if controls.get("daily_order_cap_verified") is not True:
        blockers.append("daily_order_cap_unverified")
    if controls.get("buying_power_verified") is not True:
        blockers.append("buying_power_unverified")
    if controls.get("quote_feed_entitlement_verified") is not True:
        blockers.append("quote_entitlement_unverified")
    if controls.get("approval_for_execution") is not False:
        blockers.append("execution_authorization_must_remain_off")
    # A stale account/order snapshot cannot support a pre-trade decision.
    observed = controls.get("snapshot_time")
    if not isinstance(observed, datetime) or observed.tzinfo is None:
        blockers.append("snapshot_timestamp_unverified")
    else:
        age = now.astimezone(timezone.utc) - observed.astimezone(timezone.utc)
        if not timedelta(0) <= age <= timedelta(seconds=60):
            blockers.append("snapshot_stale_or_future")
    preflight = assess_paper_option_intent(intent, account, inventory, now)
    lifecycle = inspect_options_lifecycle(
        positions, orders, kill_switch_off=True,
        snapshot_complete=controls.get("inventory_complete") is True,
        recovery_confirmed=controls.get("restart_recovery_verified") is True)
    blockers.extend(preflight["blockers"])
    blockers.extend(lifecycle["blockers"])
    return {"dry_run_eligible": not blockers,
            "blockers": sorted(set(blockers)),
            "preflight_eligible": preflight["preflight_eligible"],
            "lifecycle_verified": lifecycle["lifecycle_verified"],
            "orders_enabled": False, "execution_ready": False,
            "not_an_order_authorization": True}
