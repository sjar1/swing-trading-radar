"""Manual read-only Supabase schema inspection entry point."""
import json
import os
import sys
from intraday_durable_schema_probe import inspect

def main():
    try:
        result=inspect(os.environ.get("INTRADAY_DATABASE_URL"))
        print(json.dumps(result,sort_keys=True))
        return 0 if result["status"]=="durable_schema_readable" and result["unblocked_session_count"]==0 else 2
    except Exception as exc:
        print(json.dumps({"status":"blocked","reason":str(exc) if str(exc).startswith("durable_schema_incomplete:") else type(exc).__name__,"execution_enabled":False,"broker_writes":0},sort_keys=True))
        return 3

if __name__=="__main__":
    sys.exit(main())
