#!/usr/bin/env python3
"""Offline checks for BYND Fintel freshness semantics."""
import unittest
from datetime import datetime,timezone
from fintel_quality import assess,age_hours
NOW=datetime(2026,12,3,21,tzinfo=timezone.utc)
class TestQuality(unittest.TestCase):
    def test_timestamp(self):
        self.assertEqual(age_hours("2026-12-03T20:00:00Z",NOW),1)
    def test_missing_not_fresh(self):
        q=assess({"price":{"as_of":None},"borrow":{},"short_volume":{},"fails_to_deliver":{}},NOW)
        self.assertEqual(len(q["warnings"]),4)
        self.assertEqual(q["squeeze_status"],"UNVERIFIED")
    def test_old_borrow_not_fresh(self):
        q=assess({"price":{"as_of":"2026-12-03T20:00:00Z"},"borrow":{"asOf":"2026-11-30T00:00:00Z"}},NOW)
        self.assertEqual(q["checks"][0]["status"],"within_threshold")
        self.assertEqual(q["checks"][1]["status"],"stale")
    def test_invalid_timestamp(self):
        self.assertIsNone(age_hours("unknown",NOW))
if __name__=="__main__":
    unittest.main()
