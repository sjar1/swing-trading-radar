"""GET-only options planning readiness audit; never sends orders.

Uses actual PAPER account equity but intentionally refuses to certify aggregate
risk until all open positions and pending reservations can be reconciled.
Logs aggregate counts only, not symbols, account identifiers, quotes or balances.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
from swing_options_coverage_audit import select_candidates, BATCH_SIZE, MAX_CONTRACT_PAGE
from swing_options_liquidity_probe import inspect_sample, positive_decimal
from swing_options_market_data_probe import PAPER, DATA, UNDERLYING, get_json
from swing_options_planner import MAX_OPTIONS_ALLOCATION, MAX_SINGLE_TRADE_RISK, MAX_AGGREGATE_PORTFOLIO_RISK

MAX_SAMPLES = 20
FEE_RESERVE_PER_CONTRACT = Decimal("2.00")


def assess_premium_budget(contract, snapshot, equity, now=None):
    """Hypothetical one-long-contract premium affordability, NOT approval."""
    if not isinstance(contract, dict) or not isinstance(snapshot, dict):
        return "invalid_market_data"
    quote = snapshot.get("latestQuote")
    ask = positive_decimal(quote.get("ap")) if isinstance(quote, dict) else None
    if ask is None:
        return "invalid_ask"
    try:
        equity = Decimal(str(equity))
    except (InvalidOperation, ValueError, TypeError):
        return "invalid_equity"
    if not equity.is_finite() or equity <= 0:
        return "invalid_equity"
    if contract.get("type") not in ("call", "put"):
        return "unsupported_option_type"
    try:
        expiry = datetime.strptime(contract["expiration_date"], "%Y-%m-%d").date()
    except (KeyError, TypeError, ValueError):
        return "invalid_expiry"
    if now is None:
        now = datetime.now(timezone.utc)
    if not isinstance(now, datetime) or now.tzinfo is None:
        return "invalid_audit_time"
    dte = (expiry - now.astimezone(timezone.utc).date()).days
    if not 30 <= dte <= 60:
        return "expiry_outside_30_to_60_dte"
    debit = ask * 100 + FEE_RESERVE_PER_CONTRACT
    if debit > equity * MAX_SINGLE_TRADE_RISK:
        return "one_percent_risk_exceeded"
    if debit > equity * MAX_OPTIONS_ALLOCATION:
        return "ten_percent_options_allocation_exceeded"
    if debit > equity * MAX_AGGREGATE_PORTFOLIO_RISK:
        return "six_percent_total_risk_exceeded"
    return "hypothetical_premium_within_standalone_caps"


def summarize_planning(contracts, snapshots, equity, now):
    if not isinstance(contracts, list) or not isinstance(snapshots, dict):
        raise ValueError("Malformed inputs")
    counts = {"sampled": len(contracts), "liquidity_passed": 0,
              "standalone_premium_budget_passed": 0, "budget_rejections": {}}
    for contract in contracts:
        if not isinstance(contract, dict):
            continue
        symbol = contract.get("symbol")
        snapshot = snapshots.get(symbol)
        liquidity = inspect_sample(contract, snapshot, now)
        if not liquidity["eligible_for_further_review"]:
            continue
        counts["liquidity_passed"] += 1
        status = assess_premium_budget(contract, snapshot, equity, now)
        if status == "hypothetical_premium_within_standalone_caps":
            counts["standalone_premium_budget_passed"] += 1
        else:
            counts["budget_rejections"][status] = counts["budget_rejections"].get(status, 0) + 1
    counts.update({"portfolio_risk_verified": False, "existing_options_allocation_verified": False,
                   "pending_order_reservations_verified": False, "strategy_signal_verified": False,
                   "exit_controls_verified": False, "execution_ready": False,
                   "orders_enabled": False, "not_a_trade_recommendation": True,
                   "mode": "SWING_PAPER_OPTIONS_PLANNING_GET_ONLY"})
    return counts


def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only safety gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    now = datetime.now(timezone.utc)
    params = urlencode({"underlying_symbols": UNDERLYING, "status": "active",
                        "expiration_date_gte": (now.date()+timedelta(days=30)).isoformat(),
                        "expiration_date_lte": (now.date()+timedelta(days=60)).isoformat(),
                        "limit": MAX_CONTRACT_PAGE})
    try:
        account = get_json(PAPER + "/v2/account", key, secret)
        equity = account.get("equity")
        if equity is None or not Decimal(str(equity)).is_finite() or Decimal(str(equity)) <= 0:
            raise ValueError("Unverified account equity")
        page = get_json(PAPER + "/v2/options/contracts?" + params, key, secret)
        _, selected = select_candidates(page.get("option_contracts"))
        snapshots = {}
        for start in range(0, len(selected), BATCH_SIZE):
            symbols = [c["symbol"] for c in selected[start:start+BATCH_SIZE]]
            response = get_json(DATA + "/v1beta1/options/snapshots?" +
                                urlencode({"symbols": ",".join(symbols), "limit": BATCH_SIZE}), key, secret)
            batch = response.get("snapshots")
            if not isinstance(batch, dict):
                raise ValueError("Invalid snapshots")
            snapshots.update(batch)
        result = summarize_planning(selected, snapshots, equity, now)
        result["first_page_only"] = True
        result["account_equity_verified"] = True
        print(json.dumps(result, sort_keys=True))
    except HTTPError as exc:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False,
                          "result": "unavailable", "http_status": exc.code}))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError, TypeError):
        raise SystemExit("Read-only planning audit unavailable; no orders attempted")


if __name__ == "__main__":
    main()
