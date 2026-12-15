"""Read-only production PostgreSQL metadata inventory; never certifies writes.

Metadata visibility and has_table_privilege reflect the CURRENT connection
role only. Results are diagnostic, not an authorization decision.
"""
from intraday_production_ack_schema_audit import audit as column_audit,SchemaAuditBlocked
class MetadataAuditBlocked(RuntimeError):pass
def inspect(*,conn):
    if conn is None or not callable(getattr(conn,"transaction",None)):
        raise MetadataAuditBlocked("invalid_connection")
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,
                    has_table_privilege(c.oid,'SELECT'),
                    has_table_privilege(c.oid,'UPDATE'),
                    has_table_privilege(c.oid,'INSERT'),
                    has_table_privilege(c.oid,'DELETE')
                    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n
                    ON n.oid=c.relnamespace
                    WHERE n.nspname='intraday_paper'
                    AND c.relname IN ('sessions','order_intents') AND c.relkind IN ('r','p')
                    ORDER BY c.relname""")
                tables=cur.fetchall()
                cur.execute("""SELECT t.relname,con.conname,con.contype,
                    pg_get_constraintdef(con.oid)
                    FROM pg_catalog.pg_constraint con
                    JOIN pg_catalog.pg_class t ON t.oid=con.conrelid
                    JOIN pg_catalog.pg_namespace n ON n.oid=t.relnamespace
                    WHERE n.nspname='intraday_paper'
                    AND t.relname IN ('sessions','order_intents')
                    ORDER BY t.relname,con.conname""")
                constraints=cur.fetchall()
                cur.execute("""SELECT t.relname,i.relname,ix.indisunique,ix.indisprimary,
                    pg_get_indexdef(i.oid)
                    FROM pg_catalog.pg_index ix
                    JOIN pg_catalog.pg_class t ON t.oid=ix.indrelid
                    JOIN pg_catalog.pg_class i ON i.oid=ix.indexrelid
                    JOIN pg_catalog.pg_namespace n ON n.oid=t.relnamespace
                    WHERE n.nspname='intraday_paper'
                    AND t.relname IN ('sessions','order_intents')
                    ORDER BY t.relname,i.relname""")
                indexes=cur.fetchall()
                cur.execute("""SELECT tablename,policyname,roles,cmd,qual,with_check
                    FROM pg_catalog.pg_policies
                    WHERE schemaname='intraday_paper'
                    AND tablename IN ('sessions','order_intents')
                    ORDER BY tablename,policyname""")
                policies=cur.fetchall()
                if any(not isinstance(rows,(list,tuple)) for rows in (tables,constraints,indexes,policies)):
                    raise MetadataAuditBlocked("invalid_metadata")
                if len(tables)!=2 or {r[0] for r in tables}!={"sessions","order_intents"}:
                    raise MetadataAuditBlocked("missing_or_inaccessible_tables")
                if any(len(r)!=7 for r in tables) or any(len(r)!=4 for r in constraints) or any(len(r)!=5 for r in indexes) or any(len(r)!=6 for r in policies):
                    raise MetadataAuditBlocked("invalid_metadata")
        # Column audit opens its own independent READ ONLY transaction.
        columns=column_audit(conn=conn)
    except (MetadataAuditBlocked,SchemaAuditBlocked):raise
    except Exception as exc:raise MetadataAuditBlocked("metadata_read_failed") from exc
    return {"status":"READ_ONLY_PRODUCTION_METADATA_INVENTORY",
        "columns":columns["missing_columns"],
        "required_columns_present":columns["required_columns_present"],
        "tables":[{"name":r[0],"rls_enabled":r[1],"rls_forced":r[2],
                   "current_role_select":r[3],"current_role_update":r[4],
                   "current_role_insert":r[5],"current_role_delete":r[6]} for r in tables],
        "constraints":[{"table":r[0],"name":r[1],"type":r[2],"definition":r[3]} for r in constraints],
        "indexes":[{"table":r[0],"name":r[1],"unique":r[2],"primary":r[3],"definition":r[4]} for r in indexes],
        "rls_policies":[{"table":r[0],"name":r[1],"roles":r[2],"command":r[3],
                         "using":r[4],"check":r[5]} for r in policies],
        "privileges_certified":False,"constraints_certified":False,
        "rls_certified":False,"production_ack_writes_enabled":False,
        "execution_enabled":False,"broker_writes":0,"database_writes":0}
