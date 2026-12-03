#!/usr/bin/env python3
"""Offline smoke tests for the BYND Fintel HTML dashboard."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import fintel_dashboard

class DashboardTests(unittest.TestCase):
    def test_missing_data_and_quality_warning_render(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            sample={"symbol":"BYND","retrieved_at_utc":"2026-12-03T21:00:00Z",
                    "short_interest_access_status":403,
                    "price":{"last_price":None,"as_of":None},
                    "borrow":{"sharesAvailable":0,"asOf":"2026-11-30"},
                    "short_volume":{},"fails_to_deliver":{}}
            (root/"fintel_snapshot.json").write_text(json.dumps(sample))
            (root/"fintel_quality.json").write_text(json.dumps({"warnings":["price: missing_timestamp"],"checks":[]}))
            with patch.object(fintel_dashboard,"ROOT",root):
                fintel_dashboard.main()
            page=(root/"fintel_dashboard.html").read_text()
            self.assertIn("price: missing_timestamp",page)
            self.assertIn("ACCESS RESTRICTED",page)
            self.assertIn("UNVERIFIED",page)
            self.assertIn("NOT market-wide",page)
            self.assertNotIn("FINTEL_API_KEY",page)
if __name__=="__main__":
    unittest.main()
