"""Manual Supabase metadata inspection using a separate least-privilege role.

Never print credentials, table contents, policy expressions or raw connection errors.
No broker transport or database writes.
"""
import json,os,sys
from urllib.parse import urlsplit
from intraday_production_metadata_inventory import inspect

def main():
    url=os.environ.get("INTRADAY_SUPABASE_AUDIT_DATABASE_URL","")
    if not url or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        print("BLOCKED: separate audit secret missing or trading kill switch not set")
        return 2
    ca_path=os.environ.get("INTRADAY_SUPABASE_CA_CERT_PATH","")
    if not ca_path or not os.path.isfile(ca_path):
        print("BLOCKED: Supabase CA certificate is not configured")
        return 2
    try:
        parsed=urlsplit(url)
        if parsed.scheme not in ("postgresql","postgres") or not parsed.hostname or not parsed.username:
            raise ValueError("invalid_connection_configuration")
        import psycopg
        # Enforce TLS and read-only transactions at the client, in addition
        # to requiring a server-side role with no table write privileges.
        with psycopg.connect(url,autocommit=True,connect_timeout=8,sslmode="verify-full",sslrootcert=ca_path,
                             options="-c default_transaction_read_only=on -c statement_timeout=8000") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_setting('transaction_read_only')")
                if cur.fetchone()[0]!="on":
                    raise ValueError("read_only_not_enforced")
            result=inspect(conn=conn)
        tables=result["tables"]
        # Fail closed if connected role has any direct write privilege.
        writable=any(t["current_role_update"] or t["current_role_insert"] or t["current_role_delete"] for t in tables)
        summary={"status":"BLOCKED_WRITABLE_ROLE" if writable else "READ_ONLY_INVENTORY_COMPLETE",
                 "required_columns_present":result["required_columns_present"],
                 "missing_columns":result["columns"],
                 "tables":[{"name":t["name"],"rls_enabled":t["rls_enabled"],
                            "rls_forced":t["rls_forced"],"select":t["current_role_select"],
                            "insert":t["current_role_insert"],"update":t["current_role_update"],
                            "delete":t["current_role_delete"]} for t in tables],
                 "constraint_counts":{t:sum(x["table"]==t for x in result["constraints"]) for t in ("sessions","order_intents")},
                 "index_counts":{t:sum(x["table"]==t for x in result["indexes"]) for t in ("sessions","order_intents")},
                 "rls_policy_counts":{t:sum(x["table"]==t for x in result["rls_policies"]) for t in ("sessions","order_intents")},
                 "production_ack_writes_enabled":False,"automatic_trading_enabled":False,
                 "database_writes":0,"broker_writes":0}
        print(json.dumps(summary,sort_keys=True))
        return 3 if writable or not result["required_columns_present"] else 0
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","reason":type(exc).__name__,
                          "production_ack_writes_enabled":False,"automatic_trading_enabled":False}))
        return 3
if __name__=="__main__":sys.exit(main())
