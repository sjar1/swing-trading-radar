"""Read-only readiness audit for existing Alpaca PAPER dashboard snapshots.

The dashboard's summary is NOT a full broker history. Never infer verified
bracket linkage or stop coverage from its summary flags.
"""
import json
from pathlib import Path

SOURCE = Path("docs/data/alpaca_paper.json")
DEST = Path("docs/data/short_hold_broker_readiness.json")

def audit(snapshot):
    rows = []
    metadata = snapshot.get("entry_metadata_summary") or {}
    coverage = {x.get("ticker"): x for x in snapshot.get("protective_coverage", [])}
    relationships = {x.get("ticker"): x for x in snapshot.get("bracket_relationship_audit", [])}
    for p in snapshot.get("positions") or []:
        ticker = p.get("ticker")
        reasons = ["full_broker_order_history_not_present"]
        meta = metadata.get(ticker) or {}
        if meta.get("status") != "filled" or not meta.get("entry_filled_at"):
            reasons.append("broker_entry_fill_unverified")
        cov = coverage.get(ticker) or {}
        if cov.get("protective_order_visible") is not True:
            reasons.append("protective_stop_not_visible_in_summary")
        if (relationships.get(ticker) or {}).get("held_bracket_stop_verified") is not True:
            reasons.append("bracket_linkage_not_verified_in_summary")
        rows.append({"ticker": ticker, "status": "BROKER_HISTORY_REQUIRED",
                     "reasons": reasons, "protective_stop_verified": False,
                     "action": "READ_ONLY_REVIEW"})
    return {"mode": "PAPER_READ_ONLY", "source_snapshot_at": snapshot.get("generated_at"),
            "broker_history_complete": False, "reconciliation_authorized": False,
            "automatic_time_based_selling_enabled": False, "orders_submitted": 0,
            "orders_cancelled": 0, "positions": rows}

def main():
    try:
        result = audit(json.loads(SOURCE.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        result = {"mode": "PAPER_READ_ONLY", "error": "source_unavailable",
                  "reconciliation_authorized": False, "orders_submitted": 0,
                  "automatic_time_based_selling_enabled": False, "positions": []}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("Broker readiness: read-only; positions reviewed:", len(result["positions"]))

if __name__ == "__main__":
    main()
