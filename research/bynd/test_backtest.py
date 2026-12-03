"""Offline smoke tests; never contact Alpaca or a broker."""
import importlib.util
import pathlib
import unittest
import numpy as np
import pandas as pd

spec = importlib.util.spec_from_file_location("bynd_backtest", pathlib.Path(__file__).with_name("backtest.py"))
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

class BacktestTests(unittest.TestCase):
    def test_forward_label_never_crosses_session(self):
        idx = pd.date_range("2026-11-02 14:30", periods=80, freq="min", tz="UTC").append(
            pd.date_range("2026-11-03 14:30", periods=80, freq="min", tz="UTC"))
        close = np.linspace(5, 6, len(idx))
        frame = pd.DataFrame({"open":close,"high":close+.01,"low":close-.01,
                              "close":close,"volume":np.full(len(idx),1000)},index=idx)
        result = mod.build_features(frame)
        self.assertTrue(pd.isna(result.iloc[79]["jump_5m"]))
        self.assertTrue(pd.notna(result.iloc[20]["jump_5m"]))
        self.assertTrue(pd.isna(result.iloc[-1]["jump_30m"]))

if __name__ == "__main__":
    unittest.main()
