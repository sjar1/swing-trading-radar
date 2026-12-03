"""Offline BYND research tests: synthetic candles only, never connect to Alpaca."""
import importlib.util
import pathlib
import unittest
import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location(
    "bynd_backtest", pathlib.Path(__file__).with_name("backtest.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def candles(idx, close=None):
    if close is None:
        close = np.full(len(idx), 5.0)
    close = np.asarray(close, dtype=float)
    return pd.DataFrame({"open": close, "high": close + .01, "low": close - .01,
                         "close": close, "volume": np.full(len(idx), 1000)},
                        index=idx)


class BacktestTests(unittest.TestCase):
    def test_forward_label_never_crosses_session(self):
        idx = pd.date_range("2026-11-02 14:30", periods=80, freq="min", tz="UTC").append(
            pd.date_range("2026-11-03 14:30", periods=80, freq="min", tz="UTC"))
        result = mod.build_features(candles(idx))
        self.assertTrue(pd.isna(result.iloc[79]["jump_5m"]))
        self.assertTrue(pd.notna(result.iloc[20]["jump_5m"]))
        self.assertTrue(pd.isna(result.iloc[-1]["jump_30m"]))

    def test_intrasession_gap_resets_features_and_labels(self):
        idx = pd.date_range("2026-11-03 14:30", periods=120, freq="min", tz="UTC")
        idx = idx.delete(75)
        result = mod.build_features(candles(idx))
        self.assertTrue(pd.isna(result.iloc[70]["jump_5m"]))
        self.assertTrue(pd.isna(result.iloc[74]["jump_5m"]))
        self.assertTrue(pd.isna(result.iloc[75]["sma20"]))
        self.assertTrue(pd.isna(result.iloc[75]["vol_ratio"]))
        self.assertTrue(pd.isna(result.iloc[-1]["jump_5m"]))

    def test_forward_label_counts_intraminute_high_without_leaking(self):
        idx = pd.date_range("2026-11-03 14:30", periods=100, freq="min", tz="UTC")
        frame = candles(idx)
        frame.iloc[51, frame.columns.get_loc("high")] = 5.10
        result = mod.build_features(frame)
        self.assertEqual(result.iloc[50]["jump_5m"], 1.0)
        self.assertEqual(result.iloc[51]["jump_5m"], 0.0)

    def test_intrabar_high_does_not_imply_close_confirmed_breakout(self):
        idx = pd.date_range("2026-11-03 14:30", periods=100, freq="min", tz="UTC")
        frame = candles(idx)
        frame.iloc[51, frame.columns.get_loc("high")] = 5.10
        result = mod.build_features(frame)
        self.assertEqual(result.iloc[50]["jump_5m"], 1.0)
        self.assertEqual(result.iloc[50]["jump_close_5m"], 0.0)

    def test_close_confirmed_breakout(self):
        idx = pd.date_range("2026-11-03 14:30", periods=100, freq="min", tz="UTC")
        close = np.full(100, 5.0)
        close[51] = 5.10
        result = mod.build_features(candles(idx, close))
        self.assertEqual(result.iloc[50]["jump_close_5m"], 1.0)

    def test_quality_missing_minutes_and_invalid_ohlcv(self):
        idx = pd.date_range("2026-11-03 14:30", periods=60, freq="min", tz="UTC")
        df = candles(idx.delete(20))
        self.assertEqual(mod.data_quality(df)["missing_minutes_inside_sessions"], 1)
        df.iloc[0, df.columns.get_loc("high")] = 4.0
        self.assertEqual(mod.data_quality(df)["invalid_ohlcv_bars"], 1)

    def test_small_sample_uncertainty_and_day_concentration(self):
        idx = pd.date_range("2026-11-03 14:30", periods=100, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[60:65], "signal"] = True
        df.loc[idx[60:65], "jump_5m"] = 1.0
        stats = mod._stats(df, 5, 5)
        self.assertEqual(stats["days_with_signals"], 1)
        self.assertEqual(stats["max_signals_on_one_day"], 1)
        self.assertTrue(stats["small_sample_warning"])
        self.assertLess(stats["wilson_95pct_hit_rate_interval"][0], 1)
        self.assertEqual(stats["wilson_95pct_hit_rate_interval"][1], 1.0)

    def test_cost_stress_monotonic_across_all_horizons(self):
        idx = pd.date_range("2026-11-03 14:30", periods=130, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[70], "signal"] = True
        for horizon, target in mod.TARGETS:
            df.loc[idx[70], f"future_close_max_{horizon}m"] = 5 * (1 + target + .005)
            rates = [mod._stats(df, horizon, horizon, bps)["cost_stressed_close_hits"]
                     for bps in (0, 10, 25, 50, 100)]
            self.assertEqual(rates, sorted(rates, reverse=True))
            self.assertEqual(rates[0], 1)
            self.assertEqual(rates[-1], 0)

    def test_volume_ratio_excludes_current_candle_from_baseline(self):
        idx = pd.date_range("2026-11-03 14:30", periods=90, freq="min", tz="UTC")
        frame = candles(idx)
        frame.loc[idx[60], "volume"] = 100000
        features = mod.build_features(frame)
        self.assertAlmostEqual(features.loc[idx[60], "vol_ratio"], 100.0)
        self.assertAlmostEqual(features.loc[idx[61], "vol_ratio"], 1000 / 5950)

    def test_forward_labels_require_full_contiguous_horizon(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        idx = idx.delete(80)
        features = mod.build_features(candles(idx))
        self.assertTrue(pd.isna(features.loc[idx[75], "jump_5m"]))
        self.assertTrue(pd.isna(features.loc[idx[60], "jump_30m"]))
        self.assertTrue(pd.isna(features.iloc[-1]["jump_5m"]))

    def test_personal_research_summary_is_not_a_probability_forecast(self):
        days = pd.bdate_range("2026-11-02", periods=12)
        idx = pd.DatetimeIndex([], tz="UTC")
        for day in days:
            start = pd.Timestamp(day.date(), tz="UTC") + pd.Timedelta(hours=14, minutes=30)
            idx = idx.append(pd.date_range(start, periods=100, freq="min"))
        result = mod.evaluate(mod.build_features(candles(idx)))
        self.assertIn("horizons", result)
        for horizon, _ in mod.TARGETS:
            holdout = result["horizons"][f"{horizon}m_test"]
            self.assertEqual(holdout["signals"], 0)
            self.assertIsNone(holdout["close_confirmed_hit_rate"])

    def test_recent_momentum_detects_volume_spike(self):
        idx = pd.date_range("2026-11-03 14:30", periods=30, freq="min", tz="UTC")
        frame = candles(idx)
        frame.loc[idx[-5:], "volume"] = 5000
        result = mod.recent_momentum_context(frame)
        self.assertEqual(result["status"], "descriptive_only")
        self.assertGreater(result["recent_volume_ratio"], 2)
        self.assertEqual(result["momentum_direction"], "flat")

    def test_recent_momentum_rejects_short_session(self):
        idx = pd.date_range("2026-11-03 14:30", periods=15, freq="min", tz="UTC")
        result = mod.recent_momentum_context(candles(idx))
        self.assertEqual(result["status"], "insufficient_session_bars")

    def test_recent_momentum_is_labeled_descriptive_when_bars_are_missing(self):
        idx = pd.date_range("2026-11-03 14:30", periods=40, freq="min", tz="UTC").delete(30)
        result = mod.recent_momentum_context(candles(idx))
        self.assertEqual(result["status"], "noncontiguous_recent_window")
        self.assertIn("Missing minutes", result["note"])

    def test_market_snapshot_handles_empty_bars(self):
        empty = candles(pd.DatetimeIndex([], tz="UTC"))
        snapshot = mod.personal_market_snapshot(empty)
        self.assertEqual(snapshot["status"], "no_bars")
        self.assertEqual(snapshot["momentum"]["status"], "no_bars")

    def test_market_snapshot_reports_partial_for_short_session(self):
        idx = pd.date_range("2026-11-03 14:30", periods=15, freq="min", tz="UTC")
        snapshot = mod.personal_market_snapshot(candles(idx))
        self.assertEqual(snapshot["status"], "partial")
        self.assertEqual(snapshot["momentum"]["status"], "insufficient_session_bars")
        self.assertIn("do not estimate", snapshot["interpretation"])

    def test_market_snapshot_complete_on_contiguous_data(self):
        idx = pd.date_range("2026-11-03 14:30", periods=40, freq="min", tz="UTC")
        snapshot = mod.personal_market_snapshot(candles(idx))
        self.assertEqual(snapshot["status"], "complete")
        self.assertEqual(snapshot["momentum"]["status"], "descriptive_only")
        self.assertEqual(snapshot["price"]["last_observed_close"], 5.0)

    def test_insufficient_sessions_rejected_without_live_data(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        with self.assertRaisesRegex(RuntimeError, "at least 12 trading sessions"):
            mod.evaluate(df)

    def test_signal_cooldown_resets_on_new_session(self):
        first = pd.date_range("2026-11-02 14:30", periods=110, freq="min", tz="UTC")
        second = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        idx = first.append(second)
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[first[70], "signal"] = True
        df.loc[second[70], "signal"] = True
        df.loc[[first[70], second[70]], "jump_5m"] = 1.0
        stats = mod._stats(df, 5, 5)
        self.assertEqual(stats["signals"], 2)
        self.assertEqual(stats["days_with_signals"], 2)
        self.assertEqual(stats["max_signals_on_one_day"], 1)

    def test_zero_cost_matches_close_confirmation_and_no_signals_are_safe(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        empty = mod._stats(df, 5, 5, 0)
        self.assertEqual(empty["signals"], 0)
        self.assertEqual(empty["cost_stressed_close_hits"], 0)
        self.assertIsNone(empty["cost_stressed_close_hit_rate"])
        df.loc[idx[70], "signal"] = True
        df.loc[idx[70], "future_close_max_5m"] = 5.10
        df.loc[idx[70], "jump_close_5m"] = 1.0
        stats = mod._stats(df, 5, 5, 0)
        self.assertEqual(stats["cost_stressed_close_hits"], stats["close_confirmed_hits"])

    def test_chronological_holdout_keeps_complete_sessions_separate(self):
        days = pd.bdate_range("2026-11-02", periods=12)
        idx = pd.DatetimeIndex([], tz="UTC")
        for day in days:
            start = pd.Timestamp(day.date(), tz="UTC") + pd.Timedelta(hours=14, minutes=30)
            idx = idx.append(pd.date_range(start, periods=100, freq="min"))
        df = mod.build_features(candles(idx))
        result = mod.evaluate(df)
        self.assertEqual(result["sessions"], 12)
        self.assertEqual(result["train_sessions"], 8)
        self.assertEqual(result["test_sessions"], 4)
        self.assertEqual(str(days[8].date()), result["cutoff_day"])
        self.assertEqual(
            result["horizons"]["5m_train"]["eligible_bars"] +
            result["horizons"]["5m_test"]["eligible_bars"],
            len(df.dropna(subset=["jump_5m", "vol_ratio", "sma50", "macd_hist"]))
        )

    def test_cost_scenarios_preserve_denominators_and_monotonic_hits(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[70], "signal"] = True
        df.loc[idx[70], "jump_5m"] = 1.0
        df.loc[idx[70], "jump_close_5m"] = 1.0
        df.loc[idx[70], "future_close_max_5m"] = 5.06
        scenarios = [mod._stats(df, 5, 5, bps) for bps in (0, 10, 25, 50, 100)]
        self.assertEqual([s["signals"] for s in scenarios], [1] * 5)
        hits = [s["cost_stressed_close_hits"] for s in scenarios]
        self.assertEqual(hits, sorted(hits, reverse=True))
        self.assertEqual(hits[0], 1)
        self.assertEqual(hits[-1], 0)

    def test_cost_stress_cannot_increase_close_hits(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[70], "signal"] = True
        df.loc[idx[70], "jump_5m"] = 1.0
        df.loc[idx[70], "jump_close_5m"] = 1.0
        df.loc[idx[70], "future_close_max_5m"] = 5.06
        baseline = mod._stats(df, 5, 5, 0)
        stressed = mod._stats(df, 5, 5, 50)
        self.assertEqual(baseline["cost_stressed_close_hits"], 1)
        self.assertEqual(stressed["cost_stressed_close_hits"], 0)

    def test_high_only_hit_is_reported_separately(self):
        idx = pd.date_range("2026-11-03 14:30", periods=110, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[70], "signal"] = True
        df.loc[idx[70], "jump_5m"] = 1.0
        df.loc[idx[70], "jump_close_5m"] = 0.0
        stats = mod._stats(df, 5, 5)
        self.assertEqual(stats["signals"], 1)
        self.assertEqual(stats["hits"], 1)
        self.assertEqual(stats["close_confirmed_hits"], 0)
        self.assertEqual(stats["high_only_hits"], 1)

    def test_cooldown_deduplicates_signals(self):
        idx = pd.date_range("2026-11-03 14:30", periods=100, freq="min", tz="UTC")
        df = mod.build_features(candles(idx))
        df["signal"] = False
        df.loc[idx[60:65], "signal"] = True
        df.loc[idx[60:65], "jump_5m"] = 1.0
        stats = mod._stats(df, 5, 5)
        self.assertEqual(stats["raw_candidate_signals"], 5)
        self.assertEqual(stats["signals"], 1)
        self.assertEqual(stats["hits"], 1)


if __name__ == "__main__":
    unittest.main()
