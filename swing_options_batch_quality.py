"""Read-only audit quality diagnostics; no order eligibility or writes."""
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation

def number(value):
    try:
        n=Decimal(str(value))
        return n if n.is_finite() else None
    except (ValueError,TypeError,InvalidOperation):
        return None

def snapshot_quality_diagnostic(contracts,snapshots,now):
    if not isinstance(contracts,list) or not isinstance(snapshots,dict) or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("Invalid snapshot inputs")
    if any(not isinstance(c,dict) for c in contracts):
        raise ValueError("Invalid contracts")
    missing=bad_quote=crossed=stale=0
    for c in contracts:
        s=snapshots.get(c.get("symbol"))
        if not isinstance(s,dict):
            missing+=1
            continue
        q=s.get("latestQuote")
        if not isinstance(q,dict):
            bad_quote+=1
            continue
        bid,ask=number(q.get("bp")),number(q.get("ap"))
        if bid is None or ask is None or bid<0 or ask<=0:
            bad_quote+=1
        elif bid>ask:
            crossed+=1
        ts=q.get("t")
        fresh=False
        if isinstance(ts,str):
            try:
                dt=datetime.fromisoformat(ts.replace("Z","+00:00"))
                if dt.tzinfo is not None:
                    age=(now.astimezone(timezone.utc)-dt.astimezone(timezone.utc)).total_seconds()
                    fresh=0<=age<=120
            except ValueError:
                pass
        if not fresh:
            stale+=1
    return {"snapshots_missing_count":missing,
            "snapshots_invalid_quote_count":bad_quote,
            "snapshots_crossed_quote_count":crossed,
            "snapshots_stale_or_undated_quote_count":stale,
            "all_option_quotes_eligible_for_execution":False,
            "execution_ready":False}

def equity_inventory_quality_diagnostic(positions):
    if not isinstance(positions,list) or any(not isinstance(p,dict) for p in positions):
        raise ValueError("Invalid positions")
    bad_qty=bad_entry=missing_symbol=duplicates=0
    seen=set()
    for p in positions:
        symbol=p.get("symbol")
        if not isinstance(symbol,str) or not symbol:
            missing_symbol+=1
        elif symbol in seen:
            duplicates+=1
        else:
            seen.add(symbol)
        qty=number(p.get("qty"))
        if qty is None or qty==0:
            bad_qty+=1
        entry=number(p.get("avg_entry_price"))
        if entry is None or entry<=0:
            bad_entry+=1
    return {"positions_invalid_quantity_count":bad_qty,
            "positions_invalid_entry_price_count":bad_entry,
            "positions_missing_symbol_count":missing_symbol,
            "positions_duplicate_symbol_count":duplicates,
            "position_valuation_verified":False,
            "portfolio_risk_verified":False,
            "execution_ready":False}
