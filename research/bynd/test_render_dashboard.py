"""Offline tests for BYND HTML report; no market-data or trading API calls."""
import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).with_name("render_dashboard.py")
spec = importlib.util.spec_from_file_location("bynd_render_dashboard", path)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class DashboardTests(unittest.TestCase):
    def test_renders_missing_data_without_fake_numbers(self):
        output = mod.render({"symbol": "BYND", "horizons": {}})
        self.assertIn("Unavailable", output)
        self.assertIn("not live quotes", output)
        self.assertIn("viewport", output)

    def test_renders_actual_backtest_json_structure(self):
        import json
        import tempfile
        from pathlib import Path
        payload = {
            "feed": "sip", "last_bar": "2026-12-03 19:00:00+00:00",
            "personal_market_snapshot": {
                "status": "complete", "as_of": "2026-12-03 19:00:00+00:00",
                "price": {"last_observed_close": 5.42,
                          "prior_candle_support_proxy": 5.12,
                          "prior_candle_resistance_proxy": 5.66},
                "momentum": {"status": "descriptive_only",
                             "five_bar_close_change_pct": 1.25,
                             "recent_volume_ratio": 2.4}},
            "horizons": {"5m_test": {"signals": 9,
                                     "close_confirmed_hit_rate": .4444,
                                     "days_with_signals": 5}},
            "research_readiness": {"status": "insufficient_holdout_signals"},
        }
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "backtest.json"
            target = Path(temp) / "dashboard.html"
            source.write_text(json.dumps(payload))
            parsed = json.loads(source.read_text())
            target.write_text(mod.render(parsed), encoding="utf-8")
            output = target.read_text()
        self.assertIn("5.42", output)
        self.assertIn("2.4", output)
        self.assertIn("44.4%", output)
        self.assertIn("insufficient_holdout_signals", output)
        self.assertIn("2026-12-03 19:00:00", output)

    def test_cli_generates_downloadable_html_artifact(self):
        import json
        import subprocess
        import sys
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "backtest.json"
            output = Path(temp) / "bynd-dashboard.html"
            source.write_text(json.dumps({
                "feed": "sip",
                "personal_market_snapshot": {
                    "status": "partial", "as_of": "2026-12-03T19:00:00+00:00",
                    "price": {"last_observed_close": 5.42},
                    "momentum": {"status": "noncontiguous_recent_window"}},
                "research_readiness": {"status": "insufficient_holdout_signals"},
            }))
            subprocess.run([sys.executable, str(path), str(source), str(output)],
                           check=True, capture_output=True, text=True)
            self.assertTrue(output.is_file())
            report = output.read_text(encoding="utf-8")
            self.assertIn("<!doctype html>", report)
            self.assertIn("5.42", report)
            self.assertIn("insufficient_holdout_signals", report)

    def test_escapes_untrusted_values(self):
        output = mod.render({"feed": "<script>alert(1)</script>",
                             "personal_market_snapshot": {"status": "<img src=x>"}})
        self.assertNotIn("<script>", output)
        self.assertNotIn("<img src=x>", output)
        self.assertIn("&lt;script&gt;", output)

    def test_displays_observed_holdout_not_probability(self):
        output = mod.render({
            "horizons": {"5m_test": {"signals": 9, "close_confirmed_hit_rate": .4444,
                                      "days_with_signals": 5}},
            "research_readiness": {"status": "insufficient_holdout_signals"},
        })
        self.assertIn("44.4%", output)
        self.assertIn("insufficient_holdout_signals", output)
        self.assertIn("not live quotes or calibrated forecasts", output)


if __name__ == "__main__":
    unittest.main()
