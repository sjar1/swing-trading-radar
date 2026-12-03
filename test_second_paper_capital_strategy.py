import unittest
from second_paper_capital_strategy import plan


class SecondPaperStrategyTests(unittest.TestCase):
    def candidate(self, **overrides):
        args = dict(equity=5000, cash=5000, price=20, spread_pct=0.0008,
                    avg_dollar_volume=50000000, existing_exposure=0,
                    positions_open=0, realized_daily_pnl=0,
                    second_account_verified=True, quote_fresh=True)
        args.update(overrides)
        return plan(**args)

    def test_large_position_still_never_executable(self):
        result = self.candidate()
        self.assertEqual(result["status"], "REVIEW_ONLY_CANDIDATE")
        self.assertEqual(result["quantity"], 200)
        self.assertEqual(result["estimated_notional"], "4000")
        self.assertEqual(result["target_limit"], "20.15")
        self.assertEqual(result["stop_price"], "19.90")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["ready_to_submit"])
        self.assertEqual(result["orders_submitted"], 0)

    def test_unverified_second_account_blocks(self):
        self.assertEqual(self.candidate(second_account_verified=False)["status"],
                         "BLOCKED_ACCOUNT_SEPARATION_UNVERIFIED")

    def test_stale_quote_blocks(self):
        self.assertEqual(self.candidate(quote_fresh=False)["status"], "BLOCKED_STALE_QUOTE")

    def test_daily_loss_blocks(self):
        self.assertEqual(self.candidate(realized_daily_pnl=-100)["status"], "BLOCKED_DAILY_LOSS_LIMIT")

    def test_position_cap_blocks(self):
        self.assertEqual(self.candidate(positions_open=3)["status"], "BLOCKED_POSITION_CAP")

    def test_spread_and_liquidity_blocks(self):
        self.assertEqual(self.candidate(spread_pct=0.005)["status"], "BLOCKED_SPREAD")
        self.assertEqual(self.candidate(avg_dollar_volume=1000)["status"], "BLOCKED_LIQUIDITY")

    def test_total_exposure_and_cash_limit(self):
        self.assertEqual(self.candidate(existing_exposure=4450)["status"], "BLOCKED_INSUFFICIENT_CAPITAL")
        self.assertEqual(self.candidate(cash=200)["quantity"], 10)

    def test_invalid_nan_fails_closed(self):
        self.assertEqual(self.candidate(equity="NaN")["status"], "BLOCKED_INVALID_DATA")


if __name__ == "__main__":
    unittest.main()
