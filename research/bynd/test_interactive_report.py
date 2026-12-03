"""Offline tests for the BYND HTML research report (no market-data or broker calls)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("interactive_report.py")

class InteractiveReportTests(unittest.TestCase):
    def test_report_contains_timestamped_signals_and_cost_filters(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            report = {
                "symbol": "BYND", "feed": "sip", "bars": 200,
                "first_bar": "2026-11-01 14:30:00+00:00",
                "last_bar": "2026-11-02 20:59:00+00:00",
                "research_readiness": {"status": "insufficient_holdout_signals"},
                "cost_sensitivity": {
                    str(cost): {"5m_test": {"signals": 2, "close_confirmed_hits_after_cost": 1,
                                            "hit_rate_after_cost": 0.5}}
                    for cost in (0, 10, 25, 50, 100)
                },
                "recent_price_context": {"as_of": "2026-11-02 20:59:00+00:00",
                                         "last_observed_close": 1.25},
            }
            events = [{"timestamp": "2026-11-02T15:15:00Z", "close": 1.25,
                       "vol_ratio": 2.3, "jump_5m": 1,
                       "jump_15m": 0, "jump_30m": None}]
            (directory / "backtest.json").write_text(json.dumps(report))
            (directory / "signal_events.json").write_text(json.dumps(events))
            subprocess.run([sys.executable, str(SCRIPT), "--results", str(directory)],
                           check=True, capture_output=True, text=True)
            html = (directory / "interactive_report.html").read_text()
            for expected in ("2026-11-02T15:15:00Z", "America/New_York",
                             "America/Chicago", "100", "DATA STALE",
                             "UNVERIFIED", "Export filtered CSV"):
                self.assertIn(expected, html)
            self.assertNotIn("APCA_API_SECRET_KEY", html)

    def test_report_without_signal_events_is_explicitly_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "backtest.json").write_text(json.dumps({"symbol": "BYND"}))
            subprocess.run([sys.executable, str(SCRIPT), "--results", str(directory)],
                           check=True, capture_output=True, text=True)
            html = (directory / "interactive_report.html").read_text()
            self.assertIn('"events": []', html)

if __name__ == "__main__":
    unittest.main()
