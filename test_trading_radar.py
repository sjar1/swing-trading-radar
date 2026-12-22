import unittest
import pandas as pd
from unittest.mock import patch
from trading_radar import position, indicators, evaluate, evaluate_indicators
from backtest import compare_breakouts
from swing_universe_limits import meets_universe_limits

class RadarTests(unittest.TestCase):
    def test_swing_observations(self):
        from intraday_execute import swing_context
        from datetime import datetime, timezone
        from copy import deepcopy
        now = datetime(2026, 12, 21, 16, tzinfo=timezone.utc)
        days = [7,8,9,10,11,14,15,16,17,18]
        bars = [dict(t=f"2026-12-{d:02}T05:00:00Z", h=12, l=8, c=10 if d<14 else 11, v=100)
                for d in days]
        spy = [dict(b,c=10) for b in bars]
        item = dict(qualified=True, score=95, entry_observations=[dict(rvol=v) for v in (1.5,1.25,1.4)])
        copy = deepcopy(item)
        quote = dict(t=now.isoformat(),bp=11,ap=11.01)
        result = swing_context(item,bars,spy,quote,now)
        self.assertEqual(item, copy)
        self.assertTrue(result["accelerating"] and result["sustained_volume"])
        self.assertEqual((result["pressure_5d"],result["vs_spy_pp"],result["cost_per_share"]),(.5,10,.02))
        for q in (dict(quote,bp=12),dict(quote,t="2026-12-21T15:58:00Z"),{}):
            self.assertEqual(swing_context({},bars[:-1],spy,q,now), {})

    def test_swing_research_follows_paper_sample(self):
        from swing_target_study import advance
        def sample(minute,price,state):
            stamp=f"2026-12-21T16:{minute:02}:00+00:00"
            s=dict(ticker="TEST",price=price,signal_trade_at=stamp,entry_standard={"version":2},
                   entry_confirmation="confirmed",swing_context=dict(cost_per_share=.02,ask=10,spread=.01))
            return advance(state,dict(generated_at=stamp,signals=[s]),
                           dict(orders_submitted_this_run=[] if minute else [dict(ticker="TEST",limit=10,stop=9)]))
        state={}
        for i,p in enumerate([10,10,9.5,11.3,12]):
            state=sample(i*2,p,state)
        case=state["completed"][0]
        self.assertTrue(case["context"]["tight_quote"])
        self.assertEqual((case["worst_sampled_r"],case["best_sampled_r"]),(-.5,1.3))

    def test_competing_entries(self):
        from alpaca_paper import ranked_entries
        rows = [{"ticker": name, "score": 100-i} for i, name in enumerate("ABCDEF")]
        def signal(name, score, rvol, volume):
            return dict(ticker=name, entry_standard={"score": score}, rvol=rvol,
                        avg_iex_daily_dollar_volume=volume)
        confirmed = {s["ticker"]: s for s in [
            signal("A", 90, 8, 9e6), signal("B", 100, 1, 8e6),
            signal("C", 100, 2, 4e6), signal("D", 100, 2, 5e6),
            signal("E", 100, 2, 5e6)]}
        for source in (rows, reversed(rows)):
            ranked = ranked_entries(source, confirmed)
            self.assertEqual([s["ticker"] for s in ranked], list("DECBA"))
            self.assertIs(ranked[0], rows[3])
            self.assertEqual([s["ticker"] for s in ranked if s["ticker"] != "D"][:2], ["E", "C"])
        self.assertEqual(ranked_entries(rows, {}), [])

    def test_signal_boundaries(self):
        from intraday_execute import entry_standard, participation_checks
        def score(gap=2, atr=2.5, volume=.95, avg15=2_000_000, avg10=3_000_000):
            checks = dict(price=True, ema20_trend=True, rsi=True, macd_positive_or_improving=True,
                          **participation_checks(volume, avg15, avg10))
            return entry_standard(checks, 10, 9, 1, gap, atr)
        self.assertEqual(score()["score"], 100)
        self.assertEqual(score(-2, 6.5)["score"], 100)
        for gap in (-2.01, 2.01):
            self.assertFalse(score(gap)["checks"]["gap"]["passed"])
        for params in [dict(atr=2.49), dict(atr=6.51), dict(volume=.9499),
                       dict(avg15=1_999_999), dict(avg10=2_999_999.99)]:
            self.assertFalse(score(**params)["passed"])

    def test_refresh_on_screen_change(self):
        from datetime import datetime, timezone, timedelta
        from refresh_universe import current_rotation, screening_config
        POOL = [f"TEST{i}" for i in range(500)]
        now = datetime.now(timezone.utc)
        previous = dict(generated_at=now.isoformat(), tickers=sorted(set(POOL))[:57], pool_size=84)
        self.assertFalse(current_rotation(previous, now))
        previous.update(screening=screening_config(), pool_size=len(set(POOL)))
        self.assertTrue(current_rotation(previous, now))
        self.assertFalse(current_rotation(previous, now + timedelta(days=1)))
        previous["screening"]["iex_10"] = 1
        self.assertFalse(current_rotation(previous, now))

    def test_paper_asset_screen(self):
        from alpaca_paper import paper_asset_screen, paper_buy_available
        good = dict(symbol="F", status="active", tradable=True, **{"class": "us_equity"})
        with patch("alpaca_paper.request", return_value=[
                good, dict(good, symbol="AMC", tradable=False),
                dict(good, symbol="SOFI", status="inactive"),
                dict(good, symbol="T", tradable="true"),
                dict(good, symbol="GM", **{"class": "crypto"}), None]):
            self.assertEqual(paper_asset_screen()["symbols"], ["F"])
        with patch("alpaca_paper.request", return_value=good):
            self.assertTrue(paper_buy_available("F"))
            self.assertFalse(paper_buy_available("GM"))
        with patch("alpaca_paper.request", side_effect=RuntimeError("offline")):
            self.assertFalse(paper_asset_screen()["verified"])
            self.assertFalse(paper_buy_available("F"))

    def test_rotation_keeps_full_eligible_pool(self):
        from refresh_universe import choose
        POOL = ["BRK.B"] + [f"TEST{i}" for i in range(500)]
        bars = pd.DataFrame({"Close": 10, "High": 10.1, "Low": 9.9, "Volume": 500000}, index=range(65))
        data = {ticker: bars for ticker in POOL}
        data[POOL[0]] = bars.assign(High=14, Low=6, Volume=5000000)
        data["THIN"] = bars.assign(Volume=1)
        selected = [row["ticker"] for row in choose(data)]
        self.assertGreater(len(selected), 213)
        self.assertCountEqual(selected, set(POOL))
        self.assertEqual(selected[0], POOL[0])
        self.assertNotIn("THIN", selected)

    def test_universe_price_and_liquidity_boundaries(self):
        self.assertTrue(meets_universe_limits(0.40, 4_000_000))
        self.assertTrue(meets_universe_limits(60, 4_000_000))
        self.assertTrue(meets_universe_limits(0.39, 10_000_000))
        self.assertTrue(meets_universe_limits(60.01, 10_000_000))
        self.assertFalse(meets_universe_limits(10, 3_999_999))

        self.assertTrue(meets_universe_limits(5000, 10_000_000))
        for price in (0, -1, float("inf"), float("nan")):
            self.assertFalse(meets_universe_limits(price, 10_000_000))

    def test_directory_pagination_and_liquidity(self):
        from refresh_universe import screen_iex
        from datetime import datetime, timezone
        now = datetime(2026, 12, 21, tzinfo=timezone.utc)
        bars = [dict(t=f"2026-12-{day:02}T05:00:00Z",c=500,v=10000) for day in range(4,19)]
        pages = [dict(bars={"BRK.B":bars},next_page_token="more"),
                 dict(bars={"CHEAP":[dict(b,c=.25,v=20000000) for b in bars],
                            "THIN":[dict(b,v=1) for b in bars]}),
                 dict(bars={"LAST":bars})]
        with patch("intraday_execute.api",side_effect=pages) as api:
            picked, covered = screen_iex(["BRK.B","CHEAP","THIN"] + [f"S{i}" for i in range(247)] + ["LAST"],now)
            self.assertEqual(api.call_count,3)
            self.assertEqual(picked,["BRK.B","CHEAP","LAST"])
            self.assertEqual(covered,4)

    def test_position_caps(self):
        x=position(10,9,5000)
        self.assertEqual(x["shares"],75)
        self.assertEqual(x["risk"],75)
        self.assertEqual(x["target_3r"],13)
    def test_invalid_stop(self):
        self.assertEqual(position(10,10)["shares"],0)
    def test_three_to_one_target(self):
        p=position(20,19,5000)
        self.assertEqual(p["target_3r"],23)
        self.assertLessEqual(p["risk"],75)
    def test_indicators(self):
        idx=pd.date_range("2025-01-01",periods=90,freq="B")
        close=pd.Series([10+i*.05 for i in range(90)],index=idx)
        df=pd.DataFrame({"Open":close,"High":close+.1,"Low":close-.1,"Close":close,"Volume":1000000},index=idx)
        out=indicators(df)
        self.assertEqual(len(out),90)
        self.assertTrue(pd.notna(out.iloc[-1].atr))
        self.assertIsNotNone(evaluate("TEST",df))
    def test_momentum_diagnostics_and_risk_target(self):
        idx=pd.date_range("2025-01-01",periods=100,freq="B")
        close=pd.Series([8+i*.08 for i in range(100)],index=idx)
        df=pd.DataFrame({"Open":close,"High":close+.12,"Low":close-.12,
                         "Close":close,"Volume":1000000},index=idx)
        df.loc[idx[-1],"Volume"]=2500000
        result=evaluate("TEST",df)
        self.assertIn("momentum_checks",result)
        self.assertIn("momentum_rejection_reasons",result)
        if result["strategy"]=="momentum":
            self.assertTrue(result["momentum_checks"]["relative_volume"])
            stop=result["stop_reference"]
            plan=position(result["price"],stop,5000)
            self.assertEqual(plan["target_3r"],round(result["price"]+3*(result["price"]-stop),2))

    def test_weak_volume_is_rejected(self):
        idx=pd.date_range("2025-01-01",periods=100,freq="B")
        close=pd.Series([8+i*.08 for i in range(100)],index=idx)
        df=pd.DataFrame({"Open":close,"High":close+.12,"Low":close-.12,
                         "Close":close,"Volume":1000000},index=idx)
        result=evaluate("TEST",df)
        self.assertFalse(result["momentum_checks"]["relative_volume"])
        self.assertFalse(result["qualified"])

    def test_ten_day_breakout_volume_and_core_guards(self):
        idx = pd.date_range("2025-01-01", periods=70, freq="B")
        df = pd.DataFrame({"Open": 11.8, "High": 12.1, "Low": 11.6, "Close": 12.0,
            "Volume": 1_000_000, "ema20": 11.5, "ema50": 10.5, "rvol": 1.4,
            "rsi": 57.0, "macdh": 0.1, "atr": 0.4, "high10": 11.9,
            "high20": 13.0}, index=idx)
        with patch("trading_radar.indicators", return_value=df):
            signal = evaluate("TEST", df)
        self.assertEqual(signal["strategy"], "momentum")
        self.assertEqual(signal["score"], 60)
        self.assertFalse(evaluate_indicators("TEST", df, relaxed_breakout=False)["qualified"])
        self.assertTrue(signal["qualified"])
        self.assertLess(signal["stop_reference"], signal["price"])

        for field, value in (("rvol", 1.39), ("ema50", 12.1), ("rsi", 51),
                             ("macdh", 0), ("high10", 12), ("Volume", 1000)):
            with self.subTest(field=field):
                variant = df.copy()
                variant.loc[idx[-1], field] = value
                if field == "Volume":
                    variant["Volume"] = value
                with patch("trading_radar.indicators", return_value=variant):
                    result = evaluate("TEST", variant)
                self.assertFalse(result and result["qualified"])

    def test_backtest_compares_same_bars_and_uses_next_open(self):
        idx = pd.date_range("2025-01-01", periods=66, freq="B")
        df = pd.DataFrame({"Open": 12.0, "High": 12.1, "Low": 11.6, "Close": 12.0,
            "Volume": 1_000_000, "ema20": 11.5, "ema50": 10.5, "rvol": 1.4,
            "rsi": 57.0, "macdh": 0.1, "atr": 0.4, "high10": 11.9,
            "high20": 13.0}, index=idx)
        df.loc[idx[-1], "Low"] = 11.0
        with patch("backtest.indicators", return_value=df):
            small = compare_breakouts("TEST", df, initial=600)
            self.assertEqual(small["relaxed"]["closed_trades"], 0)
            report = compare_breakouts("TEST", df, initial=15000)
        self.assertEqual(report["original"]["qualified_signals"], 0)
        self.assertEqual(report["relaxed"]["qualified_signals"], 1)
        self.assertEqual(report["relaxed"]["closed_trades"], 1)
        self.assertLess(report["relaxed"]["realized_pnl"], 0)

    def test_pullback_qualifies_with_recovery_and_3r(self):
        idx=pd.date_range("2025-01-01",periods=70,freq="B")
        df=pd.DataFrame({"Open":11.8,"High":12.1,"Low":11.6,"Close":12.0,
            "Volume":1000000,"ema20":11.5,"ema50":10.5,"rvol":1.3,
            "rsi":57.0,"macdh":0.1,"atr":0.4,"high10":12.5,
            "high20":13.0},index=idx)
        df.loc[idx[-2],"Close"]=11.9
        df.loc[idx[-2],"ema20"]=11.45
        df.loc[idx[-3],"Low"]=11.48
        with patch("trading_radar.indicators",return_value=df):
            signal=evaluate("TEST",df)
        self.assertEqual(signal["strategy"],"momentum_pullback")
        self.assertTrue(signal["qualified"])
        self.assertEqual(signal["pullback_rejection_reasons"],[])
        self.assertLess(signal["stop_reference"],signal["price"])
        plan=position(signal["price"],signal["stop_reference"],5000)
        self.assertEqual(plan["target_3r"],round(signal["price"]+3*(signal["price"]-signal["stop_reference"]),2))

    def test_pullback_rejects_missing_recovery(self):
        idx=pd.date_range("2025-01-01",periods=70,freq="B")
        df=pd.DataFrame({"Open":11.8,"High":12.1,"Low":11.6,"Close":12.0,
            "Volume":1000000,"ema20":11.5,"ema50":10.5,"rvol":1.3,
            "rsi":57.0,"macdh":0.1,"atr":0.4,"high10":12.5,
            "high20":13.0},index=idx)
        df.loc[idx[-2],"High"]=12.2
        df.loc[idx[-2],"ema20"]=11.45
        df.loc[idx[-3],"Low"]=11.48
        with patch("trading_radar.indicators",return_value=df):
            signal=evaluate("TEST",df)
        self.assertFalse(signal["qualified"])
        self.assertIn("recovery",signal["pullback_rejection_reasons"])

if __name__=="__main__":unittest.main()
