"""Disposable-only child worker for real SIGKILL recovery tests."""
import os
import sys
import time
import psycopg
from intraday_fill_checkpoint_disposable import ingest_checkpoint

def fill(fid):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":"1","price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

def main():
    if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        raise RuntimeError("disposable_only")
    url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
    if "@localhost:" not in url:
        raise RuntimeError("localhost_only")
    mode=sys.argv[1]
    if mode not in ("before_commit","after_commit"):
        raise ValueError("unsupported_mode")
    with psycopg.connect(url,autocommit=True) as conn:
        if mode=="before_commit":
            # The outer transaction is deliberately left open after the nested
            # ingestion savepoint succeeds; SIGKILL must roll everything back.
            with conn.transaction():
                ingest_checkpoint(conn,"a",[fill("f1")],1)
                print("READY_BEFORE_COMMIT",flush=True)
                time.sleep(30)
        else:
            ingest_checkpoint(conn,"a",[fill("f1")],1)
            print("READY_AFTER_COMMIT",flush=True)
            time.sleep(30)

if __name__=="__main__":
    main()
