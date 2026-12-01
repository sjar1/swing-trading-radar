"""Bounded disposable-only retries for transient PostgreSQL ingestion errors.

Retry only PostgreSQL SQLSTATE 40P01, 40001 and 55P03.
Each attempt is a fresh transaction managed by ingest().
No broker API or production database access.
"""
import time
import psycopg
from intraday_atomic_fill_ingestion import ingest

RETRYABLE_STATES=frozenset(("40P01","40001","55P03"))

class RetryExhausted(RuntimeError):
    pass

def ingest_with_retries(conn,account_id,activities,*,max_attempts=3,base_delay=0.02,
                        attempt_fn=ingest,sleep_fn=time.sleep):
    if not isinstance(max_attempts,int) or isinstance(max_attempts,bool) or not 1<=max_attempts<=5:
        raise ValueError("invalid_attempt_limit")
    if not isinstance(base_delay,(int,float)) or not 0<=base_delay<=0.25:
        raise ValueError("invalid_retry_delay")
    for attempt in range(1,max_attempts+1):
        try:
            result=attempt_fn(conn,account_id,activities)
            if not isinstance(result,dict) or result.get("certified") is not False or result.get("execution_enabled") is not False:
                raise ValueError("unexpected_ingestion_result")
            return {**result,"attempts":attempt,"entry_permitted":False,
                    "execution_enabled":False,"certified":False}
        except psycopg.Error as exc:
            if exc.sqlstate not in RETRYABLE_STATES:
                raise
            if attempt==max_attempts:
                raise RetryExhausted("transient_database_failure_retry_limit") from exc
            # Never retry an active/aborted transaction or silently roll back caller work.
            if conn.info.transaction_status.name!="IDLE":
                raise RuntimeError("connection_not_idle_after_failed_transaction") from exc
            sleep_fn(base_delay*(2**(attempt-1)))
    raise AssertionError("unreachable")
