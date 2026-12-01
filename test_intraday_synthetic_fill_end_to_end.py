"""Disposable-only end-to-end synthetic PAPER fill parser and ledger reconciliation."""
import os
import unittest
from decimal import Decimal
from pathlib import Path
import psycopg
from intraday_alpaca_fill_parser import normalize_fills,FillParseBlocked

TABLE="intraday_paper.broker_fills_disposable"
def fixture(fid="f1",side="buy",qty="1.25"):
    return {"id":fid,"order_id":"o1","symbol":"F","side":side,"qty":qty,
        "price":"10.50","transaction_time":"2026-12-01T15:00:00Z",
        "activity_type":"FILL"}

def compare(account,broker,stored):
    if any(row["account_id"]!=account for row in broker+stored):
        return {"status":"BLOCKED_ACCOUNT_MISMATCH","certified":False}
    b={row["fill_id"]:row for row in broker}
    l={row["fill_id"]:row for row in stored}
    if len(b)!=len(broker) or len(l)!=len(stored):
        return {"status":"BLOCKED_DUPLICATE","certified":False}
    fields=("order_id","symbol","side","quantity","price")
    return {"status":"SYNTHETIC_COMPARISON_UNCERTIFIED",
        "missing":len(b.keys()-l.keys()),"unexpected":len(l.keys()-b.keys()),
        "mismatched":sum(any(b[k][f]!=l[k][f] for f in fields) for k in b.keys()&l.keys()),
        "certified":False}

class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_safety_flags_required")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        cls.conn=psycopg.connect(cls.url,connect_timeout=5)
        cls.conn.autocommit=True
        with cls.conn.cursor() as c:c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as c:c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
        cls.conn.close()
    def setUp(self):
        with self.conn.cursor() as c:c.execute(f"TRUNCATE {TABLE}")
    def insert(self,records):
        with self.conn.cursor() as c:
            for r in records:
                c.execute(f"""INSERT INTO {TABLE}
                    (account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                    tuple(r[k] for k in ("account_id","fill_id","order_id","symbol","side","quantity","price","filled_at")))
    def read(self,account="a"):
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute("SET TRANSACTION READ ONLY")
                c.execute(f"""SELECT account_id,fill_id,order_id,symbol,side,quantity,price
                    FROM {TABLE} WHERE account_id=%s""",(account,))
                keys=("account_id","fill_id","order_id","symbol","side","quantity","price")
                return [dict(zip(keys,row)) for row in c.fetchall()]
    def test_matching_nonempty_synthetic_history(self):
        records=normalize_fills([fixture(),fixture("f2","sell","0.5")],"a")
        self.insert(records)
        result=compare("a",records,self.read())
        self.assertEqual((result["missing"],result["unexpected"],result["mismatched"]),(0,0,0))
        self.assertFalse(result["certified"])
    def test_missing_ledger_fill(self):
        records=normalize_fills([fixture(),fixture("f2")],"a")
        self.insert(records[:1])
        self.assertEqual(compare("a",records,self.read())["missing"],1)
    def test_unexpected_ledger_fill(self):
        records=normalize_fills([fixture(),fixture("f2")],"a")
        self.insert(records)
        self.assertEqual(compare("a",records[:1],self.read())["unexpected"],1)
    def test_quantity_mismatch(self):
        records=normalize_fills([fixture()],"a")
        self.insert(records)
        changed=normalize_fills([fixture(qty="3")],"a")
        self.assertEqual(compare("a",changed,self.read())["mismatched"],1)
    def test_side_mismatch(self):
        records=normalize_fills([fixture()],"a")
        self.insert(records)
        changed=normalize_fills([fixture(side="sell")],"a")
        self.assertEqual(compare("a",changed,self.read())["mismatched"],1)
    def test_invalid_broker_record_not_inserted(self):
        with self.assertRaises(FillParseBlocked):
            self.insert(normalize_fills([fixture(qty="NaN")],"a"))
        self.assertEqual(len(self.read()),0)
    def test_cross_account_rejected(self):
        records=normalize_fills([fixture()],"b")
        self.assertEqual(compare("a",records,[])["status"],"BLOCKED_ACCOUNT_MISMATCH")
    def test_restart_persists_records(self):
        records=normalize_fills([fixture()],"a")
        self.insert(records)
        with psycopg.connect(self.url,connect_timeout=5) as other:
            with other.cursor() as c:
                c.execute(f"SELECT count(*) FROM {TABLE}")
                self.assertEqual(c.fetchone()[0],1)
if __name__=="__main__":unittest.main()
