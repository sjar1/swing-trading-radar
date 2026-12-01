"""Offline, static repository workflow/secret boundary inventory. No network or secrets."""
import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
NAMES=("ALPACA_API_KEY","ALPACA_API_SECRET","ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET","INTRADAY_DATABASE_URL","DATABASE_URL")
patterns={n:re.compile(r"(?<![A-Z0-9_])"+re.escape(n)+r"(?![A-Z0-9_])") for n in NAMES}
files=sorted([*ROOT.glob("*.py"),*ROOT.glob(".github/workflows/*.yml"),*ROOT.glob(".github/workflows/*.yaml")])
rows=[]
for f in files:
 s=f.read_text(errors="replace")
 found=sorted(n for n,p in patterns.items() if p.search(s))
 if not found:continue
 rows.append(dict(path=str(f.relative_to(ROOT)),secret_names=found,
   scheduled=bool(re.search(r"(?m)^\s+schedule:\s*$",s)) if f.suffix in (".yml",".yaml") else None,
   order_submission_indicators=bool(re.search(r"alpaca_paper\.py|/v2/orders|submit_order|place_order",s,re.I))))
original=[x for x in rows if x["path"]==".github/workflows/intraday-watch.yml"]
if not original or not {"ALPACA_API_KEY","ALPACA_API_SECRET"}.issubset(original[0]["secret_names"]):
 raise SystemExit("BLOCKED: original workflow credential mapping changed; review required")
if {"ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET"} & set(original[0]["secret_names"]):
 raise SystemExit("BLOCKED: original workflow mixes second-account credential names")
print(json.dumps(dict(mode="offline_static_only",files_scanned=len(files),
 secret_name_references=rows,original_intraday_watch_uses_original_credentials=True,
 broker_writes=0,database_writes=0,production_migration_allowed=False),indent=2))
