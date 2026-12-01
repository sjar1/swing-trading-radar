"""Read-only second PAPER schema relationship and privilege audit; no secrets or row data."""
import os,sys,json
def inspect(conn):
    with conn.cursor() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute("""SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull
          FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
          WHERE n.nspname='intraday_paper' AND c.relname='sessions'
          ORDER BY a.attnum""")
        sessions=[dict(table=t,column=a,type=typ,not_null=nn) for t,a,typ,nn in c.fetchall()]
        c.execute("""SELECT con.conname, con.conrelid::regclass::text,
                  con.confrelid::regclass::text,pg_get_constraintdef(con.oid)
          FROM pg_constraint con
          WHERE con.contype='f' AND
          (con.conrelid IN ('intraday_paper.sessions'::regclass,'intraday_paper.order_intents'::regclass,'intraday_paper.order_events'::regclass)
          OR con.confrelid IN ('intraday_paper.sessions'::regclass,'intraday_paper.order_intents'::regclass,'intraday_paper.order_events'::regclass))
          ORDER BY 2,1""")
        fks=[dict(source=s,target=t,definition=d) for _,s,t,d in c.fetchall()]
        c.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,
          pg_get_userbyid(c.relowner)=current_user,
          has_table_privilege(current_user,c.oid,'SELECT'),
          has_table_privilege(current_user,c.oid,'INSERT'),
          has_table_privilege(current_user,c.oid,'UPDATE')
          FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname='intraday_paper'
          AND c.relname IN ('sessions','order_intents','order_events')""")
        grants=[dict(table=t,rls_enabled=r,force_rls=f,role_owner=o,select_grant=sel,insert_grant=ins,update_grant=upd) for t,r,f,o,sel,ins,upd in c.fetchall()]
        c.execute("""SELECT has_schema_privilege(current_user,'intraday_paper','USAGE'),
          has_schema_privilege(current_user,'intraday_paper','CREATE')""")
        usage,create=c.fetchone()
    return dict(session_columns=sessions,foreign_keys=fks,table_permissions=grants,
                schema_usage=usage,schema_create=create,
                role_separation_verified=False,backups_verified=False,
                database_writes=0,broker_writes=0,execution_enabled=False)
if __name__=="__main__":
    if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("INTRADAY_RELATIONSHIP_PROBE")!="YES":
        sys.exit("BLOCKED: read-only mode required")
    url=os.getenv("INTRADAY_DATABASE_URL")
    if not url:sys.exit("BLOCKED: missing database connection")
    try:
        import psycopg
        with psycopg.connect(url,connect_timeout=8,sslmode="require") as conn:
            result=inspect(conn)
        print(json.dumps(result,sort_keys=True))
        print("READ ONLY: no role creation, migration or order execution")
    except Exception:
        print("BLOCKED: relationship inventory failed; no changes made")
        sys.exit(1)
