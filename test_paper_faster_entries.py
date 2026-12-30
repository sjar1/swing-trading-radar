import unittest
from alpaca_paper import trade_plan, sized_plan

class FasterPaperEntryTests(unittest.TestCase):
    def test_fed_windows(self):
        from datetime import datetime
        from alpaca_paper import automatic_buys_paused, fed_window, fed_entry_block
        at = datetime.fromisoformat
        for stamp, paused in [
            ("2026-12-29T15:00Z", False), ("2026-12-30T19:29:59Z", True),
            ("2026-12-30T19:30Z", False), ("2027-01-27T20:29Z", True),
            ("2027-03-17T19:30Z", False), ("2027-04-07T18:29Z", True),
            ("2027-04-07T18:30Z", False)]:
            self.assertEqual(automatic_buys_paused(at(stamp)), paused)
        _, cutoff = fed_window(at("2026-12-30T20:00Z"))
        points = [{"scan": t, "trade": t} for t in
                  ("2026-12-30T19:30Z", "2026-12-30T19:32Z", "2026-12-30T19:34Z")]
        evidence = {"entry_observations": points}
        scan = {"signals": [{"ticker": "SPY", "signal_trade_at": points[-1]["trade"]}]}
        self.assertIsNone(fed_entry_block(cutoff, evidence, scan, "positive"))
        for state in ("flat_or_down", "unavailable"):
            self.assertTrue(fed_entry_block(cutoff, evidence, scan, state))
        points[0]["trade"] = "2026-12-30T19:29Z"
        self.assertTrue(fed_entry_block(cutoff, evidence, scan, "positive"))
        self.assertIsNone(fed_entry_block(None, evidence, {}, "unavailable"))

    def test_paired_sampled_exits(self):
        from swing_target_study import advance
        def step(state, price, minute, submit=False, day=1):
            stamp = f"2026-12-{day:02}T20:{minute:02}:00+00:00"
            row = dict(ticker="TEST", price=price, signal_trade_at=stamp,
                       entry_standard={"version": 2}, entry_confirmation="confirmed")
            paper = {"orders_submitted_this_run": [dict(ticker="TEST", limit=10, stop=9)]} if submit else {}
            return advance(state, dict(generated_at=stamp, signals=[row]), paper)
        pending = step({}, 10, 0, True)
        self.assertFalse(step(pending, 10.01, 5)["active"])
        self.assertFalse(step(pending, 10, 10)["active"])
        opened = step(pending, 10, 5)
        partial = step(opened, 11.25, 10)
        self.assertFalse(partial["mean_gross_r"])
        closed = step(partial, 8.50, 15)
        self.assertEqual(closed["mean_gross_r"], {"1.0":1, "1.25":1.25, "1.5":-1.5, "2.0":-1.5})
        self.assertEqual(step(closed, 8.50, 15), closed)
        for day in range(2,6):
            opened = step(opened, 10.5, 35, day=day)
        self.assertEqual(opened["mean_gross_r"]["2.0"], .5)

    def test_short_session_study(self):
        from swing_target_study import advance
        state = {"sessions":["2026-12-" + str(d) for d in [18,21,22,23]],
                 "active":{"TEST":dict(day="2026-12-18", entry=10, stop=9, outcomes={},
                                       last="2026-12-23T20:00:00+00:00")}}
        def sample(hour):
            stamp=f"2026-12-24T{hour}:35:00+00:00"
            return advance(state, dict(generated_at=stamp, signals=[
                dict(ticker="TEST", price=10.5, signal_trade_at=stamp)]), {})
        self.assertEqual(sample(18), state)
        self.assertEqual(sample(17)["mean_gross_r"]["1.25"], .5)

    def test_bot1_buy_resume_central(self):
        from datetime import datetime
        from alpaca_paper import automatic_buys_paused
        for local, paused in [("08:30:00", False), ("08:44:59", False),
                              ("08:45:00", False), ("09:00:00", False)]:
            self.assertEqual(automatic_buys_paused(
                datetime.fromisoformat("2026-12-21T" + local + "-06:00")), paused)

    def test_same_daily_target_across_prices_and_cash_levels(self):
        from alpaca_paper import entry_dollar_target
        self.assertEqual(float(entry_dollar_target(7019.65)), 584.97)
        for price, stop, equity, cash in [(9.9, 9.4, 7200, 7200), (19.8, 18.8, 7100, 920)]:
            plan = sized_plan(dict(price=price, stop_reference=stop), equity, cash, last_equity="7200")
            self.assertEqual(plan["qty"] * plan["limit"], 600)

    def test_equal_target_respects_cash_whole_shares_and_risk(self):
        signal = dict(price=9.9, stop_reference=9.4)
        self.assertEqual(sized_plan(signal, 7200, 99)["qty"], 9)
        self.assertIsNone(sized_plan(signal, 7200, 9))
        self.assertEqual(sized_plan(signal, 7200, 7200, remaining_risk=24)["qty"], 8)
        wide = sized_plan(dict(price=9.9, stop_reference=8), 7200, 7200)
        self.assertEqual((wide["qty"], wide["risk"]), (45, 108))

    def test_same_day_entry_cycles(self):
        from datetime import datetime
        from unittest.mock import patch
        from alpaca_paper import entry_cycle, reentry_clear
        def at(minute):
            return f"2026-12-21T16:{minute:02}:00+00:00"
        now = datetime.fromisoformat(at(50))
        evidence = dict(entry_confirmation="confirmed", first_signal_trade_at=at(35),
                        signal_trade_at=at(40))
        def cycle(history, signal=evidence):
            return entry_cycle("XPEV", signal, history, now)
        buy = dict(symbol="XPEV", side="buy", id="buy", status="filled",
                   filled_qty="57", filled_at=at(10))
        sale = dict(buy, side="sell", id="sell", filled_at=at(25))
        self.assertEqual(cycle([]), ("radar-20261221-XPEV", None))
        self.assertIsNone(cycle([buy])[0])
        history = [buy, sale]
        key, reason = cycle(history)
        self.assertIsNone(reason)
        self.assertNotEqual(key, cycle([])[0])
        self.assertEqual(key, cycle([dict(buy, legs=[sale])])[0])
        self.assertEqual(key, cycle([sale, buy])[0])
        self.assertNotEqual(key, cycle(history + [dict(sale, filled_at=at(31), id="exit2")])[0])
        self.assertIsNone(cycle(history + [dict(buy, filled_at=at(32))])[0])
        self.assertIsNone(cycle(history, dict(evidence, first_signal_trade_at=at(25)))[0])
        self.assertIsNone(cycle(history, {})[0])
        self.assertIsNone(cycle([buy, dict(sale, status="partially_filled")])[0])
        for responses, expected in [
                ([history, [], [{"symbol":"F"}]], True),
                ([history, [], [{"symbol":"XPEV"}]], False),
                ([history, [{"side":"buy"}]], False),
                ([history, [{"side":"sell"}]], False),
                ([[]], False), ([RuntimeError("offline")], False)]:
            with patch("alpaca_paper.request", side_effect=responses):
                self.assertEqual(reentry_clear("XPEV", evidence, key, now), expected)

    def test_three_scan_confirmation(self):
        from datetime import datetime, timedelta, timezone
        from intraday_execute import entry_confirmation
        from alpaca_paper import three_scan_confirmation
        start = datetime(2026, 12, 21, 15, tzinfo=timezone.utc)
        def scan(seconds, prior=None, lag=1, qualified=True, price=10):
            now = start + timedelta(seconds=seconds)
            trade = now - timedelta(seconds=lag)
            s = dict(date="2026-12-21", qualified=qualified, price=price,
                     signal_trade_at=trade.isoformat(), signal_readings={"ema20":9},
                     entry_standard={"version":2,"passed":qualified})
            s["entry_confirmation"] = entry_confirmation(s, prior, now, trade)
            return s
        one = scan(0)
        two = scan(120, one)
        three = scan(240, two)
        self.assertEqual(one["entry_confirmation"], "awaiting_second_scan")
        self.assertEqual(two["entry_confirmation"], "awaiting_third_scan")
        self.assertFalse(three_scan_confirmation(dict(two, entry_confirmation="confirmed"), start+timedelta(seconds=120)))
        self.assertTrue(three_scan_confirmation(three, start+timedelta(seconds=240)))
        self.assertEqual(scan(360, three)["first_signal_trade_at"], two["signal_trade_at"])
        for bad in [scan(240,two,lag=121), scan(240,two,qualified=False),
                    scan(240,two,price=9), scan(301,two), scan(180,two),
                    scan(240,scan(120,one,qualified=False))]:
            self.assertNotEqual(bad["entry_confirmation"], "confirmed")
        self.assertFalse(three_scan_confirmation(dict(three, entry_observations=[]), start+timedelta(seconds=240)))

    def test_twenty_share_floor_after_all_limits(self):
        signal = dict(price=24.75, stop_reference=22.50)
        self.assertEqual(trade_plan(signal, 6000, 500)["qty"], 20)
        self.assertIsNone(trade_plan(signal, 6000, 499.99))
        self.assertIsNone(trade_plan(signal, 6000, 500, remaining_risk=239.99))
        self.assertEqual(trade_plan(signal, 6000, 500, remaining_risk=240)["qty"], 20)
        self.assertIsNone(trade_plan(signal, 7200, 7200, last_equity=5999))
        self.assertIsNone(trade_plan(dict(price=24.75,stop_reference=15),6000,6000))
        self.assertGreater(trade_plan(dict(price=.25,stop_reference=.22),7020,7020)["qty"],20)

    def test_each_purchase_recalculates_quarter_of_remaining_risk(self):
        signal = dict(price=9.90, stop_reference=9.00)
        remaining = 192
        for qty in (40, 30, 22):
            plan = trade_plan(signal, 7200, 7200, remaining_risk=remaining)
            self.assertEqual(plan["qty"], qty)
            self.assertLessEqual(plan["risk"], remaining / 4)
            remaining -= plan["risk"]
        self.assertIsNone(trade_plan(signal, 7200, 7200, remaining_risk=remaining))
        tighter = dict(price=9.90, stop_reference=9.50)
        self.assertEqual(trade_plan(tighter, 7200, 7200, remaining_risk=remaining)["qty"], 34)

    def test_downsize_to_remaining_portfolio_risk(self):
        signal = {"price": 31.94, "stop_reference": 26.19}
        full = sized_plan(signal, 7345.68, 9637.41)
        scaled = sized_plan(signal, 7345.68, 9637.41, remaining_risk=135.72)
        self.assertEqual((scaled["qty"], scaled["risk"]), (4, 29.12))
        for field in ("limit", "stop", "target"):
            self.assertEqual(scaled[field], full[field])
        self.assertIsNone(sized_plan(signal, 7345.68, 9637.41, remaining_risk=29.11))
        self.assertEqual(sized_plan(signal, 7345.68, 9637.41, remaining_risk=29.12)["qty"], 1)

    def test_new_entry_scales_target_and_stop_from_original_distance(self):
        plan = sized_plan({"price": 9.90, "stop_reference": 9.00}, 5000, 5000)
        self.assertEqual((plan["limit"], plan["stop"], plan["target"]), (10.00, 8.80, 11.50))
        self.assertEqual((plan["qty"], plan["risk"]), (41, 49.20))

    def test_widened_stop_must_remain_positive(self):
        self.assertIsNone(sized_plan({"price": 10, "stop_reference": 1}, 5000, 5000))

    def test_invalid_stop_rejected(self):
        self.assertIsNone(sized_plan({"price": 10, "stop_reference": 10}, 5000, 5000))

if __name__ == "__main__":
    unittest.main()
