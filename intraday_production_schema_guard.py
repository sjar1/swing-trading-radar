"""Fail-closed structural check for review-only candidate, no production access."""
EXPECTED={
"broker_fills":{"account_id":"text","fill_id":"text","order_id":"text","symbol":"text","side":"text","quantity":"numeric","price":"numeric","filled_at":"timestamp with time zone","recorded_at":"timestamp with time zone"},
"fill_checkpoint":{"account_id":"text","sequence":"bigint","fill_count":"bigint","updated_at":"timestamp with time zone"},
"fill_checkpoint_receipts":{"account_id":"text","sequence":"bigint","batch_digest":"text"},
"heartbeat_replay_watermarks":{"producer_id":"text","last_sequence":"bigint","updated_at":"timestamp with time zone"},
}
def inspect(conn):
    with conn.transaction():
        with conn.cursor() as c:
            c.execute("SET TRANSACTION READ ONLY")
            c.execute("""SELECT table_name,column_name,data_type,is_nullable
              FROM information_schema.columns WHERE table_schema='intraday_paper'""")
            rows=c.fetchall()
            c.execute("""SELECT tablename FROM pg_tables WHERE schemaname='intraday_paper'""")
            tables={r[0] for r in c.fetchall()}
            c.execute("""SELECT tablename,policyname FROM pg_policies WHERE schemaname='intraday_paper'""")
            policies=c.fetchall()
            c.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity
              FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
              WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')""")
            rls={r[0]:(r[1],r[2]) for r in c.fetchall()}
    found={}
    for table,column,typ,nullable in rows:
        found.setdefault(table,{})[column]=(typ,nullable)
    errors=[]
    for table,columns in EXPECTED.items():
        if table not in tables:errors.append("missing_table:"+table);continue
        for column,typ in columns.items():
            value=found.get(table,{}).get(column)
            if value is None:errors.append("missing_column:"+table+"."+column)
            elif value[0]!=typ or value[1]!="NO":errors.append("incompatible_column:"+table+"."+column)
        if set(found.get(table,{}))!=set(columns):errors.append("extra_columns:"+table)
    if tables-set(EXPECTED):errors.append("unexpected_tables")
    return {"compatible":not errors,"errors":errors,"rls":rls,"policy_count":len(policies),
            "production_approved":False,"execution_enabled":False}
