"""Conservative daily-bar research backtest; next-open fills and gap-aware exits."""
import argparse, json
import pandas as pd
import yfinance as yf
from alpaca_paper import trade_plan
from trading_radar import evaluate_indicators, indicators, position

def simulate(df, initial=5000, fee_bps=15):
    d=indicators(df).dropna().copy()
    cash=float(initial); trades=[]; equity=[cash]; open_trade=None
    for i in range(1,len(d)):
        x=d.iloc[i]; prev=d.iloc[i-1]
        if open_trade:
            t=open_trade; days=i-t["index"]
            # At open, adverse gaps execute at the opening price, not at stop.
            if x.Open<=t["stop"]: exit_price=float(x.Open)
            elif x.Low<=t["stop"]: exit_price=t["stop"]
            elif x.High>=t["target"]: exit_price=t["target"]
            elif days>=15: exit_price=float(x.Close)
            else: exit_price=None
            if exit_price is not None:
                proceeds=t["shares"]*exit_price*(1-fee_bps/10000)
                cash+=proceeds
                trades.append({"entry_date":t["date"],"exit_date":str(d.index[i].date()),"pnl":round(proceeds-t["cost"],2)})
                open_trade=None
        if not open_trade and prev.Close>prev.ema20 and prev.Close>prev.ema50 and prev.Close>prev.high20 and prev.rvol>=2 and 55<=prev.rsi<=75 and prev.macdh>0:
            entry=float(x.Open)*(1+fee_bps/10000)
            if entry<=float(prev.Close)*1.01 and float(x.Open)<=float(prev.Close)*1.03:
                stop=entry-2*float(prev.atr); qty=position(entry,stop,cash)["shares"]
                cost=qty*entry
                if qty and cost<=cash:
                    cash-=cost
                    open_trade={"index":i,"date":str(d.index[i].date()),"shares":qty,"stop":stop,"target":entry+2*(entry-stop),"cost":cost}
        equity.append(cash+(open_trade["shares"]*float(x.Close) if open_trade else 0))
    peak=pd.Series(equity).cummax()
    drawdown=float(((pd.Series(equity)/peak)-1).min()) if equity else 0
    wins=[t for t in trades if t["pnl"]>0]; losses=[t for t in trades if t["pnl"]<0]
    return {"trades":len(trades),"win_rate":round(len(wins)/len(trades),3) if trades else None,
            "realized_pnl":round(sum(t["pnl"] for t in trades),2),"ending_equity_marked":round(equity[-1],2),
            "max_drawdown":round(drawdown,4),"profit_factor":round(sum(t["pnl"] for t in wins)/abs(sum(t["pnl"] for t in losses)),2) if losses else None,
            "limitations":"Momentum-only prototype; no survivorship-free universe, verified historical short interest, or partial exits. Not suitable for live deployment."}

def compare_breakouts(ticker, history, initial=5000, fee_bps=15, *, swing_research=False, benchmark=None):
    """Compare both qualification rules using one daily-bar equity sleeve."""
    if len(history) < 66 or not history.index.is_monotonic_increasing or not history.index.is_unique:
        raise ValueError("At least 66 unique, chronological daily bars are required")
    bars = indicators(history)

    def replay(relaxed, research_check=None, regime=None):
        cash = float(initial)
        equity = [cash]
        held = None
        pnls = []
        qualified = 0
        for i in range(65, len(bars)):
            bar = bars.iloc[i]
            signal = evaluate_indicators(ticker, bars.iloc[:i], relaxed_breakout=relaxed)
            qualifies = signal and signal["qualified"] and signal["strategy"] == "momentum"
            if qualifies and regime is not None:
                qualifies = bool(regime.get(bars.index[i-1].date(), False))
            if qualifies and research_check is not None:
                qualifies = research_check(signal["swing_research"])
            if qualifies:
                qualified += 1
            if qualifies and held is None:
                plan = trade_plan({"price": signal["price"], "stop_reference": signal["stop_reference"]},
                                  cash, cash)
                entry = float(bar.Open) * (1 + fee_bps / 10000)
                if plan and plan["stop"] < entry <= plan["limit"]:
                    cost = plan["qty"] * entry
                    held = {**plan, "cost": cost, "entry_index": i}
                    cash -= cost

            if held:
                if bar.Open <= held["stop"]:
                    exit_price = float(bar.Open)
                elif bar.Low <= held["stop"]:
                    exit_price = held["stop"]
                elif bar.High >= held["target"]:
                    exit_price = held["target"]
                elif i - held["entry_index"] >= 4:
                    exit_price = float(bar.Close)
                else:
                    exit_price = None
                if exit_price is not None:
                    proceeds = held["qty"] * exit_price * (1 - fee_bps / 10000)
                    cash += proceeds
                    pnls.append(proceeds - held["cost"])
                    held = None
            equity.append(cash + (held["qty"] * float(bar.Close) if held else 0))

        curve = pd.Series(equity)
        return {"qualified_signals": qualified, "closed_trades": len(pnls),
                "win_rate": round(sum(pnl > 0 for pnl in pnls) / len(pnls), 3) if pnls else None,
                "realized_pnl": round(sum(pnls), 2), "ending_equity_marked": round(equity[-1], 2),
                "max_drawdown": round(float((curve / curve.cummax() - 1).min()), 4),
                "open_position_at_end": held is not None}

    report = {"ticker": ticker, "first_bar": str(bars.index[0].date()),
            "last_bar": str(bars.index[-1].date()), "signal_sessions": len(bars) - 65,
            "original": replay(False), "relaxed": replay(True),
            "assumptions": "Momentum only, one position, next-open limit eligibility, stop first "
                           "when both exits touch, five-session research exit and 15 bps per side "
                           "by default. Daily bars cannot reproduce broker fills or portfolio limits."}
    if swing_research:
        report["trend_alignment"] = replay(True, lambda metrics: metrics["trend_aligned"])
        report["strong_session_close"] = replay(
            True, lambda metrics: metrics["close_location"] is not None
            and metrics["close_location"] >= 0.75)
        report["volatility_contraction"] = replay(
            True, lambda metrics: metrics["range_contraction_5_vs_prior_20"] is not None
            and metrics["range_contraction_5_vs_prior_20"] <= 0.75)
        report["aligned_contraction_tight_risk"] = replay(
            True, lambda metrics: metrics["trend_aligned"]
            and metrics["range_contraction_5_vs_prior_20"] is not None
            and metrics["range_contraction_5_vs_prior_20"] <= 0.75
            and metrics["risk_to_setup_low_in_atr"] is not None
            and metrics["risk_to_setup_low_in_atr"] <= 1)
        if benchmark is not None:
            dates = pd.DatetimeIndex(benchmark.index)
            if len(dates) < 200 or not dates.is_monotonic_increasing or not dates.is_unique:
                raise ValueError("Benchmark needs at least 200 unique chronological daily closes")
            close = pd.to_numeric(benchmark["Close"], errors="raise")
            above_sma = dict(zip(dates.date, close > close.rolling(200).mean()))
            report["market_regime_above_200_day_average"] = replay(True, regime=above_sma)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker", default="SOFI")
    parser.add_argument("--start", default="2020-01-01")
    parser.add_argument("--end", help="Exclusive end date for downloaded bars")
    parser.add_argument("--csv", help="Local daily OHLCV CSV with a Date column")
    parser.add_argument("--compare-breakouts", action="store_true")
    parser.add_argument("--compare-swing-research", action="store_true")
    parser.add_argument("--benchmark-csv", help="SPY daily CSV with Date and Close for the regime comparison")
    args = parser.parse_args()
    if args.csv:
        df = pd.read_csv(args.csv, parse_dates=["Date"], index_col="Date").sort_index()
    else:
        df = yf.download(args.ticker, start=args.start, end=args.end, auto_adjust=True, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.empty:
        parser.error("No historical bars received")
    if args.benchmark_csv and not args.compare_swing_research:
        parser.error("--benchmark-csv requires --compare-swing-research")
    benchmark = (pd.read_csv(args.benchmark_csv, parse_dates=["Date"], index_col="Date").sort_index()
                 if args.benchmark_csv else None)
    report = (compare_breakouts(args.ticker, df, swing_research=args.compare_swing_research,
                                benchmark=benchmark)
              if args.compare_breakouts or args.compare_swing_research else simulate(df))
    print(json.dumps(report, indent=2))
