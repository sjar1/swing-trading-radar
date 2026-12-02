"""Bounded, GET-only options discovery and portfolio inventory diagnostic.

No order endpoints. Reports only aggregate counts; never approves execution.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from swing_options_coverage_audit import BATCH_SIZE
from swing_options_oi_parser import parse_open_interest
from swing_options_screen import MIN_OPEN_INTEREST
from swing_options_market_data_probe import PAPER, DATA, UNDERLYING, get_json
from swing_options_planning_audit import summarize_planning
from swing_options_risk_diagnostic import exposure_diagnostic
from swing_options_pending_diagnostic import pending_order_diagnostic
from swing_options_signal_diagnostic import signal_diagnostic
from swing_options_exposure_diagnostic import options_exposure_diagnostic
from swing_options_stop_coverage import stop_coverage_diagnostic
from swing_options_order_structure import order_structure_diagnostic
from swing_options_market_clock import market_clock_diagnostic
from swing_options_inventory_completeness import inventory_completeness_diagnostic
from swing_options_asset_class import asset_class_diagnostic
from swing_options_signal_alignment import signal_underlying_alignment
from swing_options_signal_feed_quality import signal_feed_quality
from swing_options_discovery_coverage import discovery_coverage_diagnostic, audit_time_quality_diagnostic
from swing_options_order_integrity import open_order_integrity, stock_order_overlap_diagnostic
from swing_options_batch_quality import (snapshot_quality_diagnostic,
    equity_inventory_quality_diagnostic)
from swing_options_batch_safeguards import (order_remaining_diagnostic,
    option_contract_diagnostic, risk_gate_summary)

MAX_PAGES = 3
PAGE_SIZE = 100
MAX_SNAPSHOTS = 60


def collect_candidates(fetch_page):
    """Fetch at most three pages; no unbounded pagination or duplicated tokens."""
    selected, seen_tokens, seen_symbols = [], set(), set()
    token = None
    pages = 0
    more = False
    for _ in range(MAX_PAGES):
        response = fetch_page(token)
        if not isinstance(response, dict):
            raise ValueError("Invalid contract response")
        items = response.get("option_contracts")
        if not isinstance(items, list):
            raise ValueError("Invalid contract list")
        candidates = [item for item in items if isinstance(item, dict)
                      and item.get("status") == "active"
                      and isinstance(item.get("symbol"), str) and item["symbol"]
                      and (oi := parse_open_interest(item.get("open_interest"))) is not None
                      and oi >= MIN_OPEN_INTEREST]
        pages += 1
        for contract in candidates:
            symbol = contract["symbol"]
            if symbol not in seen_symbols and len(selected) < MAX_SNAPSHOTS:
                seen_symbols.add(symbol)
                selected.append(contract)
        token = response.get("next_page_token")
        more = bool(token)
        if not more or len(selected) >= MAX_SNAPSHOTS:
            break
        if not isinstance(token, str) or token in seen_tokens:
            raise ValueError("Invalid or repeated page token")
        seen_tokens.add(token)
    return selected, pages, more


def summarize_inventory(positions, orders):
    if not isinstance(positions, list) or not isinstance(orders, list):
        raise ValueError("Invalid inventory response")
    if any(not isinstance(x, dict) for x in positions + orders):
        raise ValueError("Invalid inventory entries")
    option_positions = sum(x.get("asset_class") == "us_option" for x in positions)
    option_orders = sum(x.get("asset_class") == "us_option" for x in orders)
    order_types = {}
    for order in orders:
        kind = order.get("type")
        kind = kind if kind in ("market", "limit", "stop", "stop_limit", "trailing_stop") else "other_or_missing"
        order_types[kind] = order_types.get(kind, 0) + 1
    incomplete_order_classifications = sum(not isinstance(x.get("asset_class"), str) for x in orders)
    # A stop order is not proof of coverage: quantity, side, symbol and linkage
    # to an actual open position must all be checked before reserving risk.
    stop_orders = [x for x in orders if x.get("type") in ("stop", "stop_limit", "trailing_stop")]
    unmatched_stops = 0
    invalid_stop_prices = 0
    stop_prices_on_profit_side_of_entry = 0
    for order in stop_orders:
        # Trailing stops have trail_price/trail_percent instead of stop_price.
        # Their dynamic trigger cannot be priced as a fixed protective stop.
        if order.get("type") in ("stop", "stop_limit"):
            try:
                stop = Decimal(str(order.get("stop_price")))
                if not stop.is_finite() or stop <= 0:
                    invalid_stop_prices += 1
            except (InvalidOperation, ValueError, TypeError):
                invalid_stop_prices += 1
        matches = [p for p in positions if p.get("symbol") == order.get("symbol") and p.get("symbol")]
        if len(matches) != 1 or order.get("side") not in ("sell", "buy"):
            unmatched_stops += 1
            continue
        position = matches[0]
        try:
            qty = Decimal(str(position.get("qty")))
            order_qty = Decimal(str(order.get("qty")))
            if not qty.is_finite() or not order_qty.is_finite() or qty == 0 or order_qty <= 0:
                unmatched_stops += 1
            elif (qty > 0 and order["side"] != "sell") or (qty < 0 and order["side"] != "buy"):
                unmatched_stops += 1
            elif order_qty > abs(qty):
                unmatched_stops += 1
            elif order.get("type") in ("stop", "stop_limit"):
                try:
                    stop = Decimal(str(order.get("stop_price")))
                    entry = Decimal(str(position.get("avg_entry_price")))
                    if stop.is_finite() and stop > 0 and entry.is_finite() and entry > 0:
                        if (qty > 0 and stop >= entry) or (qty < 0 and stop <= entry):
                            stop_prices_on_profit_side_of_entry += 1
                except (InvalidOperation, TypeError, ValueError):
                    pass
        except (InvalidOperation, TypeError, ValueError):
            unmatched_stops += 1
    return {"open_positions_count": len(positions), "open_option_positions_count": option_positions,
            "open_orders_count": len(orders), "open_option_orders_count": option_orders,
            "open_order_type_counts": order_types,
            "orders_missing_asset_class_count": incomplete_order_classifications,
            "protective_stop_order_count": len(stop_orders),
            "unmatched_or_oversized_stop_order_count": unmatched_stops,
            "stop_price_risk_verified": False,
            "invalid_fixed_stop_price_count": invalid_stop_prices,
            "stop_prices_on_profit_side_of_entry": stop_prices_on_profit_side_of_entry,
            "dynamic_trailing_stops_unpriced_count": sum(x.get("type") == "trailing_stop" for x in stop_orders),
            "inventory_retrieved": True, "open_orders_page_limit": 500,
            "open_orders_completeness_verified": False,
            "open_orders_at_page_limit": len(orders) >= 500,
            "portfolio_risk_verified": False, "pending_order_reservations_verified": False,
            "existing_options_allocation_verified": False}


def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    now = datetime.now(timezone.utc)
    base = {"underlying_symbols": UNDERLYING, "status": "active",
            "expiration_date_gte": (now.date() + timedelta(days=30)).isoformat(),
            "expiration_date_lte": (now.date() + timedelta(days=60)).isoformat(),
            "limit": PAGE_SIZE}
    def fetch_page(token):
        params = dict(base)
        if token:
            params["page_token"] = token
        return get_json(PAPER + "/v2/options/contracts?" + urlencode(params), key, secret)
    try:
        account = get_json(PAPER + "/v2/account", key, secret)
        equity = Decimal(str(account.get("equity")))
        if not equity.is_finite() or equity <= 0:
            raise ValueError("Invalid account equity")
        positions = get_json(PAPER + "/v2/positions", key, secret)
        orders = get_json(PAPER + "/v2/orders?" + urlencode({"status": "open", "limit": 500}), key, secret)
        inventory = summarize_inventory(positions, orders)
        try:
            clock = get_json(PAPER + '/v2/clock', key, secret)
            clock_status = market_clock_diagnostic(clock, datetime.now(timezone.utc))
        except (HTTPError, URLError, TimeoutError, ValueError, TypeError):
            clock_status = {'market_clock_retrieved': False,
                            'market_clock_timestamp_recent_120s': False,
                            'market_clock_reports_open': False,
                            'market_clock_reports_closed': False,
                            'market_session_verified': False,
                            'options_market_session_verified': False}
        contracts, pages, more = collect_candidates(fetch_page)
        snapshots = {}
        for start in range(0, len(contracts), BATCH_SIZE):
            symbols = [c["symbol"] for c in contracts[start:start+BATCH_SIZE]]
            response = get_json(DATA + "/v1beta1/options/snapshots?" +
                                urlencode({"symbols": ",".join(symbols), "limit": BATCH_SIZE}), key, secret)
            batch = response.get("snapshots")
            if not isinstance(batch, dict):
                raise ValueError("Invalid option snapshots")
            snapshots.update(batch)
        result = summarize_planning(contracts, snapshots, equity, now)
        result.update(inventory)
        result.update(discovery_coverage_diagnostic(contracts, pages, more, snapshots))
        result.update(audit_time_quality_diagnostic(now, account))
        result.update(exposure_diagnostic(positions, orders, equity))
        result.update(pending_order_diagnostic(orders, equity))
        result.update(options_exposure_diagnostic(positions, orders))
        result.update(stop_coverage_diagnostic(positions, orders))
        result.update(order_structure_diagnostic(orders))
        result.update(inventory_completeness_diagnostic(positions, orders))
        result.update(asset_class_diagnostic(positions, orders))
        result.update(order_remaining_diagnostic(orders))
        result.update(open_order_integrity(orders))
        result.update(stock_order_overlap_diagnostic(positions, orders))
        result.update(equity_inventory_quality_diagnostic(positions))
        result.update(snapshot_quality_diagnostic(contracts, snapshots, now))
        result.update(option_contract_diagnostic(contracts, UNDERLYING, now))
        result.update(clock_status)
        try:
            with open('docs/data/signals.json', encoding='utf-8') as handle:
                signals_payload = json.load(handle)
            result.update(signal_feed_quality(signals_payload, UNDERLYING, now))
            result.update(signal_diagnostic(signals_payload, now))
            result.update(signal_underlying_alignment(signals_payload, UNDERLYING, now))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            result.update({'signal_feed_integrity_verified': False,
                           'signal_feed_entries_count': 0,
                           'signals_file_retrieved': False, 'signals_timestamp_recent_24h': False,
                           'qualified_directional_stock_signals_count': 0,
                           'options_signal_mapping_verified': False, 'strategy_signal_verified': False,
                           'matching_underlying_stock_signals_count': 0,
                           'qualified_matching_underlying_stock_signals_count': 0,
                           'signal_underlying_data_recent_24h': False,
                           'option_direction_from_stock_signal_verified': False,
                           'option_contract_signal_mapping_verified': False})
        result.update({"mode": "SWING_PAPER_OPTIONS_BUNDLED_READ_ONLY",
                       "pages_scanned": pages, "additional_pages_unscanned": more,
                       "candidate_selection": "up_to_60_oi_qualified_from_3_pages",
                       "options_market_session_verified": False, "exit_controls_verified": False,
                       "strategy_signal_verified": False, "execution_ready": False,
                       "orders_enabled": False})
        result.update(risk_gate_summary(result))
        print(json.dumps(result, sort_keys=True))
    except HTTPError as exc:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False,
                          "result": "http_unavailable", "http_status": exc.code}))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError, TypeError, KeyError):
        raise SystemExit("Bundled GET-only options audit unavailable; no orders attempted")


if __name__ == "__main__":
    main()
