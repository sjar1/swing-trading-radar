"""Read-only, metadata-only audit of shared Supabase database boundaries."""
import json,os,sys
if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("SHARED_DB_AUDIT")!="YES":
 sys.exit("BLOCKED: audit safety flags")
url=os.getenv("INTRADAY_DATABASE_URL")
if not url:sys.exit("BLOCKED: missing intraday connection secret")
import psycopg
try:
 with psycopg.connect(url,sslmode="require",connect_timeout=10,options="-c default_transaction_read_only=on") as conn:
  with conn.cursor() as c:
   c.execute("SET TRANSACTION READ ONLY")
   c.execute("SELECT current_setting('transaction_read_only'),current_database(),current_user")
   read_only,dbname,role=c.fetchone()
   if read_only!="on":raise RuntimeError("Read-only transaction not enforced")
   c.execute("""SELECT n.nspname,c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,
      pg_get_userbyid(c.relowner)
      FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname NOT IN ('pg_catalog','information_schema')
        AND n.nspname NOT LIKE 'pg_toast%'
        AND c.relkind IN ('r','p','S')
      ORDER BY n.nspname,c.relname""")
   objects=[dict(schema=s,object=n,kind=k,rls=r,force_rls=f,owner=o) for s,n,k,r,f,o in c.fetchall()]
   c.execute("""SELECT schemaname,tablename,policyname,roles,cmd,qual,with_check
      FROM pg_policies WHERE schemaname='intraday_paper' ORDER BY tablename,policyname""")
   policies=[dict(schema=s,table=t,policy=p,roles=rs,command=cmd,using=q,check=w)
     for s,t,p,rs,cmd,q,w in c.fetchall()]
   # PUBLIC is pseudo-role grantee OID 0, not a PostgreSQL role name.
   c.execute("""SELECT n.nspname,c.relname,
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a WHERE a.grantee=0 AND a.privilege_type='SELECT'),
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a WHERE a.grantee=0 AND a.privilege_type='INSERT'),
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a WHERE a.grantee=0 AND a.privilege_type='UPDATE'),
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(c.relacl,acldefault('r',c.relowner))) a WHERE a.grantee=0 AND a.privilege_type='DELETE')
      FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p') ORDER BY c.relname""")
   public_access=[dict(schema=s,table=t,select=sel,insert=ins,update=upd,delete=dele)
    for s,t,sel,ins,upd,dele in c.fetchall()]
   c.execute("""SELECT rolname,rolcanlogin,rolsuper,rolbypassrls,rolinherit
     FROM pg_roles WHERE rolname IN ('intraday_paper_runtime','postgres','anon','authenticated','service_role')
     ORDER BY rolname""")
   roles=[dict(name=n,login=l,superuser=s,bypassrls=b,inherit=i) for n,l,s,b,i in c.fetchall()]
   c.execute("""SELECT n.nspname,c.relname,pg_get_userbyid(c.relowner)
      FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind='S' ORDER BY c.relname""")
   sequences=[dict(schema=s,name=n,owner=o) for s,n,o in c.fetchall()]
   c.execute("""SELECT nspname,
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(nspacl,acldefault('n',nspowner))) a WHERE a.grantee=0 AND a.privilege_type='USAGE'),
      EXISTS(SELECT 1 FROM aclexplode(COALESCE(nspacl,acldefault('n',nspowner))) a WHERE a.grantee=0 AND a.privilege_type='CREATE')
      FROM pg_namespace WHERE nspname='intraday_paper'""")
   schema_public=[dict(schema=s,public_usage=u,public_create=cr) for s,u,cr in c.fetchall()]
   print(json.dumps(dict(database_name=dbname,connected_role=role,read_only=True,
    objects=objects,policies=policies,public_table_access=public_access,
    public_schema_access=schema_public,roles=roles,sequences=sequences,
    backup_restoration_verified=False,account_isolation_verified=False,
    production_migration_allowed=False,orders_enabled=False),default=str))
   print("AUDIT ONLY: schema metadata, no row data, no credentials, no database writes")
except Exception as exc:
 print("BLOCKED: shared database metadata audit failed",type(exc).__name__,"SQLSTATE:",getattr(exc,"sqlstate",None))
 sys.exit(1)
