# BYND intraday breakout research (isolated)

This is an exploratory **research-only** model. It does not import broker execution code, place orders, or alter Bot 1 configuration.

## Run locally or in an isolated GitHub workflow

Install the repository requirements (`pip install -r requirements.txt`). Provide Alpaca **market-data** credentials as environment variables `APCA_API_KEY_ID` and `APCA_API_SECRET_KEY`. Never commit credentials.

```bash
python research/bynd/backtest.py --days 60 --feed iex
```

Use `--feed sip` only if the Alpaca subscription permits SIP historical data. IEX is a limited venue feed and its volume is not consolidated. Historical data access and recency depend on the subscription.

## Methodology

The script downloads split-adjusted one-minute BYND bars and keeps regular US market hours. It computes trailing volume relative to the prior 20 bars, a 20-bar high breakout, 20/50-bar moving averages, and MACD. A fixed candidate signal requires a 20-bar high breakout, volume ratio >=2, price above SMA20, SMA20 above SMA50, and positive MACD histogram.

Targets: intraday high >=1% within 5 minutes, >=2% within 15 minutes, or >=3% within 30 minutes. Future windows must stay within the same session and have continuous minute timestamps. Results split chronologically into 70% training days and 30% held-out test days. This is **not** a calibrated probability predictor. Hit rates from overlapping events are correlated; data gaps, fees, spread, slippage, and false discovery remain important. Backtest thresholds must not be tuned on the held-out set.

Results are written locally to `research/bynd/results/` and are not committed. Do not enable any live/paper orders from this research.
