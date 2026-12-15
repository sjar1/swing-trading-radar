"""Manual Supabase metadata inspection using a separate least-privilege role.

Never print credentials, table contents, policy expressions or raw connection errors.
No broker transport or database writes.
"""
import json,os,sys,tempfile
from urllib.parse import urlsplit
from intraday_production_metadata_inventory import inspect

def _safe_connection_failure(exc):
    """Classify PostgreSQL failures without exposing credentials or hostnames."""
    items=[]
    current=exc
    for _ in range(4):
        if current is None:
            break
        items.append(current)
        current=getattr(current,"__cause__",None)
    codes={str(getattr(item,"sqlstate","") or "").upper() for item in items}
    if "28P01" in codes:
        return "AUTHENTICATION_REJECTED"
    if "28000" in codes:
        return "INVALID_AUTHORIZATION"
    if "3D000" in codes:
        return "DATABASE_NAME_REJECTED"
    if "42501" in codes:
        return "INSUFFICIENT_PRIVILEGES"
    detail=" ".join(str(item).lower() for item in items)
    if "eauthquery" in detail or "invalid secret format" in detail:
        return "POOLER_ROLE_CREDENTIAL_FORMAT_REJECTED"
    if "enotfound" in detail or "tenant/user" in detail:
        return "POOLER_PROJECT_OR_USERNAME_REJECTED"
    if "password authentication failed" in detail:
        return "AUTHENTICATION_REJECTED"
    if "tenant or user not found" in detail or "invalid tenant" in detail or "unknown tenant" in detail:
        return "POOLER_PROJECT_OR_USERNAME_REJECTED"
    if "unsupported startup parameter" in detail or "unsupported parameter" in detail:
        return "POOLER_STARTUP_OPTION_REJECTED"
    if "role" in detail and ("does not exist" in detail or "not permitted" in detail):
        return "ROLE_OR_POOLER_USERNAME_REJECTED"
    if "certificate verify failed" in detail or "certificate verification failed" in detail or "hostname mismatch" in detail or "self-signed certificate" in detail or "unable to get local issuer certificate" in detail:
        return "TLS_CERTIFICATE_VERIFICATION_FAILED"
    if "ssl" in detail or "tls" in detail:
        return "TLS_NEGOTIATION_FAILED"
    if "name or service not known" in detail or "could not translate host name" in detail or "nodename nor servname" in detail:
        return "DNS_RESOLUTION_FAILED"
    if "connection refused" in detail:
        return "CONNECTION_REFUSED"
    if "timed out" in detail or "timeout expired" in detail:
        return "CONNECTION_TIMEOUT"
    if "no pg_hba.conf entry" in detail:
        return "POSTGRES_ACCESS_RULE_REJECTED"
    if "server closed the connection unexpectedly" in detail or "consuming input failed" in detail:
        return "POOLER_CLOSED_CONNECTION"
    if "database" in detail and "does not exist" in detail:
        return "DATABASE_NAME_REJECTED"
    if "fatal" in detail or "connection failed" in detail or "pooler" in detail:
        return "POSTGRES_SERVER_REJECTED_CONNECTION"
    return "CONNECTION_FAILED_UNCLASSIFIED"

def main():
    url=os.environ.get("INTRADAY_SUPABASE_AUDIT_DATABASE_URL","")
    if not url or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        print("BLOCKED: separate audit secret missing or trading kill switch not set")
        return 2
    ca_pem=os.environ.get("INTRADAY_SUPABASE_CA_PEM","")
    system_ca="/etc/ssl/certs/ca-certificates.crt"
    has_project_ca=("-----BEGIN CERTIFICATE-----" in ca_pem and
                    "-----END CERTIFICATE-----" in ca_pem)
    if ca_pem and not has_project_ca:
        print(json.dumps({"status":"BLOCKED","reason":"SUPABASE_CA_CERTIFICATE_SECRET_INVALID","production_ack_writes_enabled":False,"automatic_trading_enabled":False}))
        return 2
    if not has_project_ca and not os.path.isfile(system_ca):
        print(json.dumps({"status":"BLOCKED","reason":"VERIFIED_CA_TRUST_STORE_UNAVAILABLE","production_ack_writes_enabled":False,"automatic_trading_enabled":False}))
        return 2
    try:
        parsed=urlsplit(url)
        if parsed.scheme not in ("postgresql","postgres") or not parsed.hostname or not parsed.username:
            raise ValueError("invalid_connection_configuration")
        # Validate the intended session pooler and dedicated audit role locally.
        # Never display host, username, project reference or password.
        if not parsed.hostname.endswith(".pooler.supabase.com"):
            raise ValueError("AUDIT_URL_NOT_SUPABASE_SHARED_POOLER")
        if parsed.port != 5432 or parsed.path != "/postgres":
            raise ValueError("AUDIT_URL_POOLER_PORT_OR_DATABASE_INCORRECT")
        if not parsed.username.startswith("intraday_audit_reader.") or len(parsed.username.split(".")) != 2 or not parsed.username.split(".")[1]:
            raise ValueError("AUDIT_URL_REQUIRES_CUSTOM_ROLE_DOT_PROJECT_REF")
        if not parsed.password:
            raise ValueError("AUDIT_URL_PASSWORD_MISSING")
        if parsed.query:
            raise ValueError("AUDIT_URL_UNEXPECTED_QUERY_PARAMETERS")
        import psycopg
        # Enforce TLS and read-only transactions at the client, in addition
        # to requiring a server-side role with no table write privileges.
        # The Supabase project CA is authoritative for the pooler when provided.
        # Its certificate chain may not exist in Ubuntu's public trust bundle.
        # Never accept an unverified TLS connection or skip hostname checks.
        with tempfile.TemporaryDirectory(prefix="intraday-supabase-ca-") as tmp:
            trust_path=system_ca
            if has_project_ca:
                trust_path=os.path.join(tmp,"root.crt")
                with open(trust_path,"w",encoding="ascii") as cert:
                    cert.write(ca_pem)
                    if not ca_pem.endswith("\n"):
                        cert.write("\n")
                os.chmod(trust_path,0o600)
            with psycopg.connect(url,autocommit=True,connect_timeout=8,sslmode="verify-full",sslrootcert=trust_path) as conn:
                # Session poolers may drop PostgreSQL startup options. Set and
                # verify read-only mode explicitly before any catalog inspection.
                with conn.cursor() as cur:
                    cur.execute("SET SESSION default_transaction_read_only = on")
                    cur.execute("SET SESSION statement_timeout = 8000")
                    cur.execute("SHOW default_transaction_read_only")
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
        reason=_safe_connection_failure(exc) if type(exc).__name__=="OperationalError" else (str(exc) if isinstance(exc,ValueError) and str(exc).startswith("AUDIT_URL_") else type(exc).__name__)
        print(json.dumps({"status":"BLOCKED","reason":reason,
                          "production_ack_writes_enabled":False,"automatic_trading_enabled":False}))
        return 3
if __name__=="__main__":sys.exit(main())
