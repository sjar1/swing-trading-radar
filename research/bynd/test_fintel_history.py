#!/usr/bin/env python3
"""Offline history tests; no Fintel or broker credentials."""
import unittest
from fintel_history import merge
class HistoryTests(unittest.TestCase):
    def test_deduplicate_and_order(self):
        a={"retrieved_at_utc":"2026-12-03T20:00:00Z","price":{"last_price":6.2},"borrow":{},"short_volume":{}}
        b={"retrieved_at_utc":"2026-12-03T21:00:00Z","price":{"last_price":6.3},"borrow":{},"short_volume":{}}
        result=merge(merge([],b),a)
        self.assertEqual(len(result),2)
        self.assertEqual(result[0]["last_price"],6.2)
        self.assertEqual(len(merge(result,b)),2)
    def test_missing_values_not_imputed(self):
        a={"retrieved_at_utc":"2026-12-03T21:00:00Z"}
        self.assertIsNone(merge([],a)[0]["last_price"])
if __name__=="__main__":
    unittest.main()
