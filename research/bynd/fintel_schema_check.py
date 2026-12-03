#!/usr/bin/env python3
"""Read-only Fintel BYND schema inspection; records field names, never values or credentials."""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from fintel_access_check import PATHS

def describe(obj, depth=0):
    if depth >= 3:
        return type(obj).__name__
    if isinstance(obj, dict):
        return {str(k)[:80]: describe(v, depth + 1) for k, v in list(obj.items())[:35]}
    if isinstance(obj, list):
        return {"type": "array", "length": len(obj), "first_item_shape": describe(obj[0], depth + 1) if obj else None}
    return type(obj).__name__

def main():
    key = os.environ.get("FINTEL_API_KEY")
    if not key:
        raise SystemExit("FINTEL_API_KEY is missing.")
    output = {"symbol": "BYND", "inspected_at_utc": datetime.now(timezone.utc).isoformat(),
              "note": "Field names and types only; no market values or secrets", "endpoints": {}}
    for name, path in PATHS.items():
        req = urllib.request.Request("https://api.fintel.io" + path,
              headers={"X-API-KEY": key, "Accept": "application/json", "User-Agent": "bynd-research-readonly/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=12) as response:
                data = json.loads(response.read(250000))
                output["endpoints"][name] = {"status": response.status, "shape": describe(data)}
        except urllib.error.HTTPError as exc:
            output["endpoints"][name] = {"status": exc.code}
        except (urllib.error.URLError, TimeoutError, ValueError, UnicodeDecodeError):
            output["endpoints"][name] = {"status": "unavailable"}
    folder = Path("research/bynd/results")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fintel_schema.json").write_text(json.dumps(output, indent=2))
    print("Fintel schema inspection complete; field names and types archived, no values.")
    for name, item in output["endpoints"].items():
        print(name, item["status"])

if __name__ == "__main__":
    main()
