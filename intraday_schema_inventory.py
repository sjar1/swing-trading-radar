"""Read-only inventory of existing second PAPER ledger schema and runtime grants.
Never prints database host, credentials, account IDs or row data.
"""
import os,sys,json
def audit(conn):
    with conn.cursor() as c:
        c.execute("SET TRANSACTION READ ONLY")
        c.execute("""SELECT c.relname,a.attname,format_type(a.atttypid,a.atttypmod),
          a.attnotnull,pg_get_expr(d.adbin,d.adrelid)
          FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped
          LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
          WHERE n.nspname='intraday_paper' AND c.relname IN ('order_intents','order_events')
          ORDER BY c.relname,a.attnum""")
        cols=[dict(table=t,column=col,type=typ,not_null=nn,has_default=default is not None) for t,col,typ,nn,default in c.fetchall()]
        c.execute("""SELECT c.relname,con.contype,pg_get_constraintdef(con.oid)
          FROM pg_constraint con JOIN pg_class c ON c.oid=con.conrelid
          JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname='intraday_paper' AND c.relname IN ('order_intents','order_events')
          ORDER BY c.relname,con.contype""")
        constraints=[dict(table=t,kind=k,definition=d) for t,k,d in c.fetchall()]
        c.execute("""SELECT tablename,indexdef FROM pg_indexes
          WHERE schemaname='intraday_paper' AND tablename IN ('order_intents','order_events')
          ORDER BY tablename,indexname""")
        indexes=[dict(table=t,definition=d) for t,d in c.fetchall()]
        c.execute("""SELECT c.relname,pg_get_userbyid(c.relowner)=current_user,
          c.relrowsecurity,c.relforcerowsecurity
          FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
          WHERE n.nspname='intraday_paper' AND c.relname IN ('order_intents','order_events')""")
        flags=[dict(table=t,role_is_owner=o,rls_enabled=r,force_rls=f) for t,o,r,f in c.fetchall()]
        c.execute("""SELECT tablename,cmd,roles FROM pg_policies WHERE schemaname='intraday_paper'
          AND tablename IN ('order_intents','order_events') ORDER BY tablename,cmd""")
        policies=[dict(table=t,command=cmd,roles=roles) for t,cmd,roles in c.fetchall()]
        c.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user")
        superuser,bypass=c.fetchone()
    return dict(columns=cols,constraints=constraints,indexes=indexes,flags=flags,
                policies=policies,runtime_role=dict(superuser=superuser,bypass_rls=bypass),
                database_writes=0,broker_writes=0,execution_enabled=False)
if __name__=="__main__":
    if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("INTRADAY_SCHEMA_INVENTORY")!="YES":
        sys.exit("BLOCKED: read-only mode required")
    if not os.getenv("INTRADAY_DATABASE_URL"):
        sys.exit("BLOCKED: missing database connection")
    try:
        import psycopg
        with psycopg.connect(os.environ["INTRADAY_DATABASE_URL"],connect_timeout=8,sslmode="require") as conn:
            result=audit(conn)
        print(json.dumps(result,sort_keys=True))
        print("READ ONLY: review findings before designing any persistent migration")
    except Exception:
        print("BLOCKED: schema inventory failed; no changes made")
        sys.exit(1)
