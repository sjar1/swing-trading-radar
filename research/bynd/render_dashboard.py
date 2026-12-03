#!/usr/bin/env python3
"""Render a static, read-only BYND research report from existing backtest JSON."""
import argparse
import html
import json
from pathlib import Path


def render(data):
    def esc(value):
        return html.escape("Unavailable" if value is None else str(value), quote=True)

    snapshot = data.get("personal_market_snapshot", {})
    price = snapshot.get("price", {})
    momentum = snapshot.get("momentum", {})
    horizons = data.get("horizons", {})
    rows = []
    for horizon, target in ((5, 1), (15, 2), (30, 3)):
        stats = horizons.get(f"{horizon}m_test", {})
        rate = stats.get("close_confirmed_hit_rate")
        rate_text = "Unavailable" if rate is None else f"{rate * 100:.1f}%"
        rows.append(f"<tr><td>+{target}% / {horizon} min</td><td>{esc(stats.get('signals'))}</td>"
                    f"<td>{esc(rate_text)}</td><td>{esc(stats.get('days_with_signals'))}</td></tr>")
    fields = [
        ("Last observed close", price.get("last_observed_close")),
        ("Session high", price.get("session_high")),
        ("Session low", price.get("session_low")),
        ("Recent support proxy", price.get("prior_candle_support_proxy")),
        ("Recent resistance proxy", price.get("prior_candle_resistance_proxy")),
        ("Five-bar change (%)", momentum.get("five_bar_close_change_pct")),
        ("Recent volume ratio", momentum.get("recent_volume_ratio")),
        ("Momentum", momentum.get("momentum_direction")),
    ]
    tiles = "".join(f"<div class='tile'><small>{esc(k)}</small><strong>{esc(v)}</strong></div>" for k, v in fields)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BYND Research Snapshot</title>
<style>
:root{{font-family:system-ui,sans-serif;color-scheme:light dark}}
body{{max-width:960px;margin:auto;padding:20px;line-height:1.5}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:12px}}
.tile{{border:1px solid #8887;border-radius:12px;padding:14px}}
small,strong{{display:block}}small{{opacity:.8}}strong{{font-size:1.35rem;overflow-wrap:anywhere}}
table{{border-collapse:collapse;width:100%}}th,td{{padding:10px;text-align:left;border-bottom:1px solid #8887}}
.tablewrap{{overflow-x:auto}}.notice{{border-left:4px solid #888;padding-left:12px}}
</style></head><body><main>
<h1>BYND personal research</h1>
<p class="notice">Historical snapshot, not live quotes or calibrated forecasts. No trading instructions or brokerage connection.</p>
<p><b>Data timestamp:</b> {esc(snapshot.get("as_of", data.get("last_bar")))};
<b>Feed:</b> {esc(data.get("feed"))};
<b>Snapshot:</b> {esc(snapshot.get("status"))}</p>
<section><h2>Observed price and momentum</h2><div class="grid">{tiles}</div></section>
<section><h2>Historical holdout breakout observations</h2><div class="tablewrap">
<table><thead><tr><th>Target</th><th>Signals</th><th>Close-confirmed hit rate</th><th>Days with signals</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div></section>
<p class="notice">Readiness: {esc(data.get("research_readiness", {}).get("status"))}.
Small samples and missing candles can make observed hit rates misleading. Support and resistance are recent extrema, not validated price barriers.</p>
</main></body></html>"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_text())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(render(data), encoding="utf-8")


if __name__ == "__main__":
    main()
