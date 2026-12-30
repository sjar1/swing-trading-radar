"""Publish bounded, credential-free Trading Radar scan and order activity history."""
import json
from pathlib import Path
from math import isfinite
from decimal import Decimal
from datetime import datetime,timezone
p=Path("docs/data")
def read(name,default):
    try:return json.loads((p/name).read_text())
    except (OSError,ValueError):return default
signals=read("intraday_signals.json",{})
paper=read("alpaca_paper.json",{})
history=read("trading_activity.json",[])
if not isinstance(history,list):history=[]
rows=signals.get("signals",[])
qualified=[x.get("ticker") for x in rows if x.get("qualified")]
rejected=sorted((x for x in rows if not x.get("qualified")),key=lambda x:(len(x.get("rejection_reasons",[])),abs(float(x.get("rvol",0))-1.2)))[:10]
same_scan = (bool(signals.get("generated_at")) and paper.get("scan_type") == "intraday"
             and paper.get("signal_scan_at") == signals["generated_at"])
orders = [{"ticker": order["ticker"], "qty": order["qty"]}
          for order in paper.get("orders_submitted_this_run", [])] if same_scan else None
decisions = {row["ticker"]: row.get("held_at_scan")
             for row in paper.get("execution_diagnostics", {}).get("candidate_decisions", [])} if same_scan else {}
owned = [ticker for ticker in qualified if decisions.get(ticker) is True]
new = [ticker for ticker in qualified if decisions.get(ticker) is False]
ownership_known = len(owned) + len(new) == len(qualified)
REASON_LABELS = {
    "below_minimum_shares": "Too few shares fit the cash, allocation or risk limits",
    "remaining_risk_below_one_share": "Portfolio risk room is too low for one share",
    "aggregate_risk_budget_exhausted": "Portfolio risk budget is exhausted",
    "no_eligible_add_on_shares": "No additional shares fit the add-on checks",
    "existing_client_order": "An order already exists for this entry opportunity",
    "awaiting_post_exit_confirmation": "Waiting for three qualifying scans after the sale",
    "unverified_exit": "No verified full exit after the latest buy",
    "reentry_not_clear": "Re-entry blocked by position, open order or unverified broker state",
    "existing_position_or_pending_entry": "Existing holding or pending entry blocked this order",
    "position_capacity_reached": "All position slots are in use",
    "unverified_existing_position_risk": "Existing position risk could not be verified",
    "invalid_or_unaffordable_trade_plan": "No valid, affordable order size",
    "add_on_requires_current_intraday_signal_and_account_binding": "Add-on requires a current signal and verified PAPER account",
    "add_on_requires_long_position": "Add-on requires a long position",
    "market_closed": "Market closed",
}
diagnostics = paper.get("execution_diagnostics", {}) if same_scan else {}
details = []
for row in diagnostics.get("candidate_decisions", []):
    ticker = row["ticker"]
    if ticker not in qualified or row.get("execution_status") == "SUBMITTED":
        continue
    reason = row.get("reason")
    preview = row.get("add_on_preview", {})
    label = REASON_LABELS.get(reason)
    if reason == "no_eligible_add_on_shares" and preview.get("coverage") not in (None, "verified"):
        label = "Existing linked exit coverage could not be verified"
    elif reason == "no_eligible_add_on_shares" and preview.get("quote", {}).get("status") not in (None, "verified"):
        label = "A usable fresh quote was unavailable"
    if not label:
        label = REASON_LABELS.get(diagnostics.get("execution_reason"), "No order submitted for this ticker")
    risk = row.get("portfolio_risk_available", preview.get("available_portfolio_risk",
                   diagnostics.get("available_risk_budget")))
    if isinstance(risk, (int, float)) and isfinite(risk):
        label += f" (${risk:,.2f} portfolio risk available)"
    if reason == "remaining_risk_below_one_share" and "max_entry_at_fixed_stop" in row:
        ceiling = row["max_entry_at_fixed_stop"]
        stop = row["planned_stop"]
        if ceiling is None:
            label += f"; no cent-priced entry above the ${stop:.2f} stop fits"
        else:
            label += (f"; scanned limit ${row['scanned_entry_limit']:.2f}; "
                      f"one-share limit up to ${ceiling:.2f} if stop stays at ${stop:.2f}")
    if reason == "below_minimum_shares":
        label += f" ({row.get('affordable_shares', 0)} available, {row.get('minimum_shares', diagnostics.get('minimum_entry_shares', 20))} required)"
    details.append(f"{ticker}: {label}")

reason = "No stocks passed all entry filters"
if qualified:
    if not same_scan:
        reason = "Execution details unavailable for this scan"
    else:
        reason = " | ".join((["PAPER orders submitted"] if orders else []) + details)
        reason = reason or "No PAPER orders submitted"

previous = next((row for row in reversed(history)
                 if row.get("broker_snapshot_at") and row["broker_snapshot_at"] != paper.get("generated_at")), {})
held_now = paper.get("positions_at_scan")
closed = []
if same_scan and isinstance(held_now, dict) and previous:
    cutoff = datetime.fromisoformat(previous["broker_snapshot_at"])
    fills_by_ticker = {}
    for fill in paper.get("recent_filled_sells", []):
        if datetime.fromisoformat(fill["filled_at"]) > cutoff:
            ticker = fill["ticker"]
            fills_by_ticker[ticker] = fills_by_ticker.get(ticker, Decimal(0)) + Decimal(fill["qty"])
    for ticker, qty in previous.get("held_shares", {}).items():
        if ticker not in held_now and fills_by_ticker.get(ticker, 0) == Decimal(qty):
            closed.append({"ticker": ticker, "qty": qty})

activity = [f"{order['ticker']}: {order['qty']} PAPER buy shares ordered" for order in orders or []]
activity += [f"{sale['ticker']}: position closed, {sale['qty']} shares sold" for sale in closed]
risk_after = paper.get("projected_risk_after_orders", {}) if same_scan else {}
if activity and risk_after:
    activity.append(f"Estimated portfolio risk after this scan: ${risk_after['total']:,.2f}; "
                    f"remaining: ${risk_after['available']:,.2f}")
explanation = " | ".join(activity) if activity else (
    "No Automatic Trading Occurred" if same_scan else "Execution details unavailable for this scan")

if same_scan and paper.get("execution_diagnostics", {}).get("buy_pause_until"):
    reason = "Automatic PAPER buys paused until " + paper["execution_diagnostics"]["buy_pause_until"]
    explanation = reason + (" | " + explanation if activity else "")

entry={"timestamp":signals.get("generated_at",datetime.now(timezone.utc).isoformat()),
       "evaluated":len(rows),"qualified":qualified,
       "closest":[{"ticker":x.get("ticker"),"price":x.get("price"),"rvol":x.get("rvol"),
                   "failed":x.get("rejection_reasons",[])} for x in rejected],
       "orders_submitted":orders,
       "qualified_owned": owned if ownership_known else None,
       "qualified_new": new if ownership_known else None,
       "reason":reason, "activity_explanation":explanation,
       "portfolio_risk_remaining":risk_after.get("available"),
       "closed_positions":closed,
       "broker_snapshot_at":paper["generated_at"] if same_scan else None,
       "held_shares":{row["ticker"]: row["shares"] for row in paper.get("positions", [])} if same_scan else {}}
if not history or history[-1].get("timestamp")!=entry["timestamp"]:
    # Store the rolling study once. It has no role in execution or order sizing.
    from swing_target_study import advance
    prior = history[-1].get("target_study", {}) if history else {}
    try:
        entry["target_study"] = advance(prior, signals, paper if same_scan else {})
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        print("Study skipped:", type(error).__name__)
        entry["target_study"] = prior
    blocked = diagnostics.get("blocked_study", [])
    entry["blocked_entries"] = [{"ticker": x["ticker"], "reason": x["reason"]} for x in blocked]
    saved = history[-1].get("blocked_replay", {}) if history else {}
    try:
        # Independent simulations. Do not count repeated scans as new trades.
        day = signals["generated_at"][:10]
        seen = set(saved.get("seen", [])) if saved.get("day") == day else set()
        fresh = [x for x in blocked if x["ticker"] not in seen and x["ticker"] not in saved.get("active", {})]
        replay = advance(saved, signals, {"orders_submitted_this_run": fresh})
        for x in fresh:
            case = replay["active"].get(x["ticker"])
            if case:
                case["block_reason"] = x["reason"]
                seen.add(x["ticker"])
        replay.update(day=day, seen=sorted(seen))
        entry["blocked_replay"] = replay
    except (KeyError, TypeError, ValueError, ArithmeticError):
        entry["blocked_replay"] = saved
    if history:
        history[-1].pop("blocked_replay", None)
        history[-1].pop("target_study", None)
    history.append(entry)
(p/"trading_activity.json").write_text(json.dumps(history[-500:],indent=2)+"\n")
print("Activity recorded:",entry["evaluated"],"evaluated,",len(qualified),"qualified,",len(orders) if orders is not None else "unknown","orders in matching paper snapshot")
