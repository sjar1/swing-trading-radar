"""Production acknowledgment schema compatibility audit. Strictly read-only.

This checks whether the existing production schema can support a reviewed,
versioned, compare-and-swap broker acknowledgment writer. It does not implement
or enable that writer and cannot authorize broker submissions.
"""
class SchemaAuditBlocked(RuntimeError):pass
REQUIRED={
 "order_intents":{"client_order_id","session_date","state","broker_order_id","version"},
 "sessions":{"session_date","trading_blocked"},
}
def audit(*,conn):
    if conn is None or not callable(getattr(conn,"transaction",None)) or not callable(getattr(conn,"cursor",None)):
        raise SchemaAuditBlocked("invalid_connection")
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""SELECT table_name,column_name,is_nullable,data_type
                    FROM information_schema.columns
                    WHERE table_schema='intraday_paper'
                      AND table_name IN ('order_intents','sessions')""")
                rows=cur.fetchall()
                if not isinstance(rows,(list,tuple)):
                    raise SchemaAuditBlocked("invalid_metadata")
                observed={}
                for row in rows:
                    if not isinstance(row,(list,tuple)) or len(row)!=4:
                        raise SchemaAuditBlocked("invalid_column_metadata")
                    table,column,nullable,datatype=row
                    if table not in REQUIRED or not isinstance(column,str) or nullable not in ("YES","NO") or not isinstance(datatype,str):
                        raise SchemaAuditBlocked("invalid_column_metadata")
                    if column in observed.setdefault(table,{}):
                        raise SchemaAuditBlocked("duplicate_column")
                    observed[table][column]={"nullable":nullable,"type":datatype}
                missing={t:sorted(columns-set(observed.get(t,{}))) for t,columns in REQUIRED.items()}
                # An audit of columns alone cannot establish constraints,
                # indexes, transaction semantics, privileges or RLS.
    except SchemaAuditBlocked:raise
    except Exception as exc:raise SchemaAuditBlocked("schema_read_failed") from exc
    return {"status":"READ_ONLY_PRODUCTION_SCHEMA_AUDIT",
            "missing_columns":missing,
            "required_columns_present":all(not v for v in missing.values()),
            "constraints_verified":False,"privileges_verified":False,
            "row_level_security_verified":False,
            "atomic_ack_writer_certified":False,
            "production_ack_writes_enabled":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
