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
