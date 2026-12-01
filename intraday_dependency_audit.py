"""Read-only second PAPER ledger dependency inventory; metadata only."""
import os,json,sys
def inspect(conn):
 with conn.cursor() as c:
  c.execute("SET TRANSACTION READ ONLY")
  c.execute("""SELECT cl.relname,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull
    FROM pg_class cl JOIN pg_namespace n ON n.oid=cl.relnamespace
    JOIN pg_attribute a ON a.attrelid=cl.oid AND a.attnum>0 AND NOT a.attisdropped
    WHERE n.nspname='intraday_paper' AND cl.relname='equity_samples' ORDER BY a.attnum""")
  cols=[dict(column=name,type=typ,not_null=nn) for _,name,typ,nn in c.fetchall()]
  c.execute("""SELECT cl.relname,con.contype,pg_get_constraintdef(con.oid)
    FROM pg_constraint con JOIN pg_class cl ON cl.oid=con.conrelid
    JOIN pg_namespace n ON n.oid=cl.relnamespace WHERE n.nspname='intraday_paper'
    AND cl.relname IN ('sessions','equity_samples') ORDER BY cl.relname,con.contype""")
  constraints=[dict(table=t,kind=k,definition=d) for t,k,d in c.fetchall()]
  c.execute("""SELECT tablename,indexdef FROM pg_indexes WHERE schemaname='intraday_paper'
    AND tablename IN ('sessions','equity_samples') ORDER BY tablename,indexname""")
  indexes=[dict(table=t,definition=d) for t,d in c.fetchall()]
  c.execute("""SELECT event_object_table,trigger_name,action_timing,event_manipulation
    FROM information_schema.triggers WHERE event_object_schema='intraday_paper'
    AND event_object_table IN ('sessions','equity_samples','order_intents','order_events')
    ORDER BY event_object_table,trigger_name""")
  triggers=[dict(table=t,name=name,timing=timing,event=event) for t,name,timing,event in c.fetchall()]
  c.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,
    pg_get_userbyid(c.relowner)=current_user
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='intraday_paper' AND c.relname IN ('sessions','equity_samples')""")
  security=[dict(table=t,rls=r,force_rls=f,current_role_owns=o) for t,r,f,o in c.fetchall()]
 return dict(equity_columns=cols,constraints=constraints,indexes=indexes,triggers=triggers,
             security=security,account_isolation_verified=False,backup_restore_verified=False,
             production_changes=0,broker_orders=0)
if __name__=="__main__":
 if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("INTRADAY_DEPENDENCY_AUDIT")!="YES":
  sys.exit("BLOCKED: read-only mode required")
 if not os.getenv("INTRADAY_DATABASE_URL"):sys.exit("BLOCKED: missing intraday DB secret")
 try:
  import psycopg
  with psycopg.connect(os.environ["INTRADAY_DATABASE_URL"],connect_timeout=8,sslmode="require") as conn:
   result=inspect(conn)
  print(json.dumps(result,sort_keys=True))
  print("READ ONLY: migration not authorized; account ownership and backups unverified")
 except Exception:
  print("BLOCKED: dependency inventory failed without changes")
  sys.exit(1)
