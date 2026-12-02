"""Read-only Alpaca PAPER account evidence for options safeguards.

Only GET requests via the existing fixed-host get_json transport. No order mutations.
Output is aggregate and excludes credentials, account IDs and symbols.
"""
import json
import os
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from swing_options_market_data_probe import PAPER, get_json
from swing_options_paper_portfolio_reconciliation import reconcile_portfolio
from swing_options_paper_linked_protection import inspect_linked_protection
from swing_options_paper_nested_orders import inspect_nested_orders
from swing_options_paper_individual_orders import inspect_individual_linked_orders
from swing_options_paper_position_risk import position_risk_evidence
from swing_options_paper_order_roles import classify_stock_orders
from swing_options_paper_coverage_matrix import coverage_matrix
from swing_options_paper_exit_integrity import inspect_exit_integrity

def decimal(value):
    try:
        x = Decimal(str(value))
        return x if x.is_finite() and x >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None

def level(value):
    if isinstance(value, bool) or not isinstance(value, int) or value not in (0,1,2,3):
        return None
    return value

def summarize_account(account, configuration):
    """Separate reported brokerage eligibility from optional configuration evidence.

    Missing configuration maximum is *not* interpreted as level zero or an
    account restriction: Alpaca reports the effective level on the account.
    Missing blocking/status flags still fail closed.
    """
    if not isinstance(account, dict) or not isinstance(configuration, dict):
        raise ValueError("Invalid account/configuration response")
    approved = level(account.get("options_approved_level"))
    effective = level(account.get("options_trading_level"))
    maximum = level(configuration.get("max_options_trading_level"))
    equity = decimal(account.get("equity"))
    options_bp = decimal(account.get("options_buying_power"))
    buying_power = decimal(account.get("buying_power"))
    active_unblocked = (
        account.get("status") == "ACTIVE"
        and account.get("trading_blocked") is False
        and account.get("account_blocked") is False
        and configuration.get("suspend_trade") is False
    )
    effective_level_verified = (
        approved is not None and effective is not None and effective <= approved
    )
    config_max_verified = maximum is not None
    config_consistent = maximum is None or (
        approved is not None and effective is not None
        and effective <= maximum
    )
    valid = (
        effective_level_verified and config_consistent and active_unblocked
        and equity is not None and equity > 0
        and options_bp is not None and buying_power is not None
    )
    return {
        "paper_account_evidence_valid": valid,
        "options_approved_level": approved,
        "options_trading_level": effective,
        "max_options_trading_level": maximum,
        "configuration_max_options_level_verified": config_max_verified,
        "effective_options_level_verified": effective_level_verified and config_consistent,
        "level_2_buy_calls_puts_supported": valid and effective >= 2,
        "level_3_spreads_supported": valid and effective >= 3,
        "equity_available": equity is not None and equity > 0,
        "options_buying_power_available": options_bp is not None,
        "general_buying_power_available": buying_power is not None,
        "account_active_and_unblocked": active_unblocked,
    }

def summarize_inventory(positions, orders):
    if not isinstance(positions, list) or not isinstance(orders, list):
        raise ValueError("Invalid inventory")
    if any(not isinstance(x, dict) for x in positions + orders):
        raise ValueError("Invalid inventory item")
    return {"positions_count": len(positions), "open_orders_count": len(orders),
            "options_positions_count": sum(x.get("asset_class") == "us_option" for x in positions),
            "options_open_orders_count": sum(x.get("asset_class") == "us_option" for x in orders),
            "open_order_page_limit_reached": len(orders) >= 500,
            "open_order_inventory_complete_verified": False,
            "positions_and_orders_risk_reconciled": False}

def fetch_evidence(fetch, now):
    """Injectable GET-only fetcher; returns summaries and in-memory raw data for future checks."""
    if not isinstance(now, datetime) or now.tzinfo is None:
        raise ValueError("Timezone-aware audit time required")
    account = fetch(PAPER + "/v2/account")
    config = fetch(PAPER + "/v2/account/configurations")
    positions = fetch(PAPER + "/v2/positions")
    orders = fetch(PAPER + "/v2/orders?" + urlencode({"status":"open","limit":500,"nested":"true"}))
    summary = summarize_account(account, config)
    summary.update(summarize_inventory(positions, orders))
    risk = reconcile_portfolio(account, positions, orders)
    exit_integrity = inspect_exit_integrity(positions, orders)
    summary.update(exit_integrity)
    coverage = coverage_matrix(positions, orders)
    summary.update(coverage)
    roles = classify_stock_orders(positions, orders)
    summary.update(roles)
    position_risk = position_risk_evidence(positions, orders)
    summary.update({"stock_stop_trigger_loss_estimate":position_risk["stock_stop_trigger_loss_estimate"],
                    "stock_positions_with_indicative_stop_estimate":position_risk["stock_positions_with_indicative_stop_estimate"],
                    "stock_positions_without_indicative_stop_estimate":position_risk["stock_positions_without_indicative_stop_estimate"],
                    "stock_maximum_loss_certified":False,
                    "stock_position_risk_blockers":position_risk["blockers"]})
    protection = inspect_linked_protection(positions, orders)
    nested = inspect_nested_orders(orders)
    individual = inspect_individual_linked_orders(fetch, PAPER, orders)
    summary.update(individual)
    summary.update({"nested_order_structure_valid":nested["nested_structure_valid"],
                    "nested_order_blockers":nested["blockers"],
                    "nested_child_order_count":nested["nested_child_order_count"],
                    "active_nested_stop_candidate_count":nested["active_nested_stop_candidate_count"],
                    "linked_roots_missing_legs":nested["linked_roots_missing_legs"],
                    "nested_protective_coverage_verified":False})
    summary.update({"stock_protection_verified": protection["protection_verified"],
                    "stock_protection_blockers": protection["blockers"],
                    "stock_positions_with_matching_simple_stop_quantity": protection["stock_positions_with_matching_simple_stop_quantity"],
                    "stock_positions_without_simple_stop": protection["stock_positions_without_simple_stop"],
                    "stock_positions_ambiguous_simple_stop": protection["stock_positions_ambiguous_simple_stop"],
                    "linked_order_count": protection["linked_order_count"]})
    summary.update({"portfolio_risk_reconciled": risk["risk_reconciled"],
                    "portfolio_risk_blockers": risk["blockers"],
                    "pending_option_buy_limit_reservation": risk["pending_option_buy_limit_reservation"],
                    "pending_stock_buy_limit_reservation": risk["pending_stock_buy_limit_reservation"],
                    "long_option_entry_premium_estimate": risk["long_option_entry_premium_estimate"],
                    "portfolio_estimates_not_certified": risk["estimates_are_not_certified_portfolio_risk"]})
    summary.update({"mode":"PAPER_OPTIONS_ACCOUNT_EVIDENCE_GET_ONLY",
                    "snapshot_time_utc":now.astimezone(timezone.utc).isoformat(),
                    "orders_enabled":False, "execution_ready":False,
                    "broker_data_connected":True})
    return summary, {"account":account,"config":config,"positions":positions,"orders":orders}

def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    def fetch(url):
        if not url.startswith(PAPER + "/v2/"):
            raise ValueError("Only fixed PAPER API GET paths allowed")
        return get_json(url,key,secret)
    try:
        summary, _ = fetch_evidence(fetch,datetime.now(timezone.utc))
        print(json.dumps(summary,sort_keys=True))
    except (HTTPError,URLError,TimeoutError,ValueError,TypeError,KeyError):
        print(json.dumps({"mode":"PAPER_OPTIONS_ACCOUNT_EVIDENCE_GET_ONLY",
                          "broker_data_connected":False,"orders_enabled":False,
                          "execution_ready":False,"result":"unavailable_or_invalid"}))
        raise SystemExit(1)

if __name__ == "__main__":
    main()
