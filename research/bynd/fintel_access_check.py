#!/usr/bin/env python3
"""Read-only Fintel BYND entitlement probe. Never print credentials or raw API errors."""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

PATHS = {
    "short_interest": "/v1/securities/US/BYND/short-interest",
    "short_interest_summary": "/v1/securities/US/BYND/short-interest/summary",
    "borrow_rate": "/v1/securities/US/BYND/borrow-rate",
    "short_volume": "/v1/securities/US/BYND/short-volume",
    "short_borrow_history": "/v1/securities/US/BYND/short-borrow/history",
    "fails_to_deliver": "/v1/securities/US/BYND/fails-to-deliver",
    "security_profile": "/v1/securities/US/BYND",
    "last_price": "/v1/securities/US/BYND/last-price",
}
def main():
    key = os.environ.get("FINTEL_API_KEY")
    if not key:
        raise SystemExit("FINTEL_API_KEY secret not available; no requests made.")
    output = {"symbol": "BYND", "checked_at_utc": datetime.now(timezone.utc).isoformat(),
              "purpose": "read-only endpoint access probe", "endpoints": {}}
    for name, path in PATHS.items():
        request = urllib.request.Request("https://api.fintel.io" + path,
                  headers={"X-API-KEY": key, "Accept": "application/json",
                           "User-Agent": "bynd-research-readonly/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                status = response.status
                # Read only bounded response to avoid excessive bandwidth.
                raw = response.read(250000)
                try:
                    body = json.loads(raw)
                    shape = "object" if isinstance(body, dict) else "array" if isinstance(body, list) else "scalar"
                except (ValueError, UnicodeDecodeError):
                    shape = "unparseable_or_truncated"
                output["endpoints"][name] = {"http_status": status, "response_shape": shape}
        except urllib.error.HTTPError as exc:
            output["endpoints"][name] = {"http_status": exc.code, "response_shape": "not_inspected"}
        except (urllib.error.URLError, TimeoutError):
            output["endpoints"][name] = {"http_status": None, "response_shape": "network_error"}
    directory = Path("research/bynd/results")
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "fintel_access_check.json").write_text(json.dumps(output, indent=2))
    print("Fintel read-only BYND access check complete. Status codes only; see artifact.")
    for name, result in output["endpoints"].items():
        print(name + ": " + str(result["http_status"]))

if __name__ == "__main__":
    main()
