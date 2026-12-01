"""Read-only production schema compatibility check for blocked-session bootstrap."""
import json,os,sys
if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("SHARED_SCHEMA_COMPAT_AUDIT")!="YES":
 sys.exit("BLOCKED: read-only audit guard")
if not os.getenv("INTRADAY_DATABASE_URL"):sys.exit("BLOCKED: database secret missing")
import psycopg
try:
 with psycopg.connect(os.environ["INTRADAY_DATABASE_URL"],sslmode="require",connect_timeout=10,
  options="-c default_transaction_read_only=on -c statement_timeout=8000") as conn:
  with conn.cursor() as c:
   c.execute("SET TRANSACTION READ ONLY")
   c.execute("SELECT current_setting('transaction_read_only')")
   if c.fetchone()[0]!="on":raise RuntimeError("transaction_not_read_only")
   c.execute("""SELECT a.attname,a.attnotnull,pg_get_expr(d.adbin,d.adrelid) AS default_expression,
     a.attgenerated,a.attidentity
     FROM pg_attribute a JOIN pg_class t ON t.oid=a.attrelid
     JOIN pg_namespace n ON n.oid=t.relnamespace
     LEFT JOIN pg_attrdef d ON d.adrelid=t.oid AND d.adnum=a.attnum
     WHERE n.nspname='intraday_paper' AND t.relname='sessions'
       AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum""")
   cols=[dict(column=n,not_null=nn,has_default=default is not None,
     default_expression=default,generated=generated,identity=identity)
     for n,nn,default,generated,identity in c.fetchall()]
   if not cols:raise RuntimeError("sessions_table_not_found")
   rev=next((x for x in cols if x["column"]=="revision"),None)
   if not rev: status="BLOCKED_revision_column_missing"
   elif rev["not_null"] and not (rev["has_default"] or rev["generated"] or rev["identity"]):
    status="BLOCKED_bootstrap_omits_required_revision"
   else:status="revision_omission_may_be_compatible_check_other_constraints"
   print(json.dumps(dict(mode="read_only",schema="intraday_paper",table="sessions",
    columns=cols,revision_compatibility=status,production_writes=0,
    broker_orders=0,migration_approved=False),default=str))
   print("READ ONLY: this audit does not certify full bootstrap or runtime compatibility")
except Exception as exc:
 print("BLOCKED: schema compatibility audit failed",type(exc).__name__,"SQLSTATE:",getattr(exc,"sqlstate",None))
 sys.exit(1)
