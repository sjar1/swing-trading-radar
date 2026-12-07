import unittest
from intraday_ledger_schema_assessment import assess
class SchemaTests(unittest.TestCase):
    def test_empty_schema_fails_closed(self):
        r=assess([])
        self.assertEqual(r["fill_capable_table_count"],0)
        self.assertFalse(r["execution_enabled"])
    def test_complete_columns_remain_uncertified(self):
        columns=("fill_id","order_id","symbol","side","quantity","account_id")
        r=assess([("public","intraday_fills",c) for c in columns])
        self.assertEqual(r["fill_capable_table_count"],1)
        self.assertFalse(r["durable_fill_ledger_verified"])
    def test_partial_table_not_capable(self):
        r=assess([("public","intraday_intents","order_id")])
        self.assertEqual(r["fill_capable_table_count"],0)
    def test_invalid_metadata_rejected(self):
        with self.assertRaises(ValueError):assess([("public","intraday_fills",None)])
if __name__=="__main__":unittest.main()
