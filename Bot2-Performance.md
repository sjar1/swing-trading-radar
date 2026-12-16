# Bot 2 · Day Trader
### Historical validation · Research only
2026-01-02 through 2026-11-30 · 220 sessions · 208 candidates

Simulated outcomes after modeled costs. Candidates are evaluated independently before profitability filtering. Totals do not represent account returns.

| Entry | Outcomes | Wins | Net |
|---|---:|---:|---:|
| Original | 58 | 24 | −$30.55 |
| +1¢ eligible | 112 | 51 | −$51.06 |

### Risk and consistency

| Metric | Base | Trial |
|---|---:|---:|
| Win rate | 41.4% | 45.5% |
| Net per outcome | −$0.53 | −$0.46 |
| Profit factor | 0.77 | 0.77 |
| Max decline | $67.71 | $101.64 |

Max decline measures the largest drop from a prior peak in cumulative daily simulated results. Profit factor divides net gains on winners by absolute losses on losers.

### Chronological checks

Each block uses up to 55 recorded sessions. Counts include completed simulations only. These dates have already informed research.

| Through | Base · n | Trial · n |
|---|---:|---:|
| 2026-03-23 | −$19.52 · 23 | −$29.28 · 40 |
| 2026-06-15 | −$12.20 · 19 | −$28.41 · 32 |
| 2026-09-09 | −$20.86 · 10 | −$25.32 · 28 |
| 2026-11-30 | $22.03 · 6 | $31.95 · 12 |

<details><summary>Inspect the opportunities affected by the one-cent rule</summary>

These groups use the original outcome. The trial can change both the number of entries and the sizes of positions.

| Original status | Cases | Trial outcomes | Trial net |
|---|---:|---:|---:|
| Above limit | 64 | 54 | −$19.04 |
| Completed | 2 | 2 | $8.14 |
| Other | 9 | 0 | $0.00 |

</details>

### Dependence on the best day

Days with completed outcomes only. The last column removes the highest net day in each row independently.

| Window | Green days | Net ex-best |
|---|---:|---:|
| Full base | 19/42 | −$41.19 |
| Full trial | 38/81 | −$61.70 |
| Last 55 base | 5/5 | $12.75 |
| Last 55 trial | 8/11 | $22.50 |


### Which entry conditions held up?

Each cell shows net after costs and completed outcomes. Rows overlap. Low cost means modeled round-trip cost at most 20% of planned risk. The recent window covers the last 55 sessions.

The prior-only rule requires 20 earlier completed outcomes in the same price and cost group and a positive average net result per dollar risked. It learns separately for each version after each session. All comparisons are exploratory.

#### Original limits

| Condition | Earlier | Recent |
|---|---:|---:|
| All | −$52.58 · 52 | $22.03 · 6 |
| Under $20 | −$42.76 · 39 | $21.50 · 3 |
| Low cost | −$29.68 · 25 | $21.50 · 3 |
| Both | −$13.19 · 17 | $21.50 · 3 |
| Other entries | −$39.39 · 35 | $0.53 · 3 |
| Before noon ET | −$15.09 · 20 | $16.21 · 3 |
| Reward ≥ 2× risk | — | $1.30 · 1 |
| Current score positive | −$5.27 · 1 | — |
| Prior-only rule | — | — |

Under $20 with low cost, by period

| Through | Wins / outcomes | Net |
|---|---:|---:|
| 2026-03-23 | 3 / 11 | −$20.58 |
| 2026-06-15 | 3 / 6 | $7.39 |
| 2026-09-09 | — | — |
| 2026-11-30 | 3 / 3 | $21.50 |

#### One-cent trial

| Condition | Earlier | Recent |
|---|---:|---:|
| All | −$83.01 · 100 | $31.95 · 12 |
| Under $20 | −$62.75 · 63 | $31.47 · 6 |
| Low cost | −$70.46 · 49 | $36.41 · 6 |
| Both | −$38.57 · 31 | $34.59 · 5 |
| Other entries | −$44.44 · 69 | −$2.64 · 7 |
| Before noon ET | −$36.70 · 40 | $25.66 · 4 |
| Reward ≥ 2× risk | −$1.43 · 1 | $1.30 · 1 |
| Current score positive | −$6.23 · 4 | — |
| Prior-only rule | −$5.83 · 2 | −$1.76 · 3 |

Under $20 with low cost, by period

| Through | Wins / outcomes | Net |
|---|---:|---:|
| 2026-03-23 | 3 / 15 | −$30.06 |
| 2026-06-15 | 5 / 11 | −$5.10 |
| 2026-09-09 | 2 / 5 | −$3.41 |
| 2026-11-30 | 5 / 5 | $34.59 |


### Change in net result
**−$20.51** across 49 sessions with a change. Approximate 95% range from 5,000 paired daily bootstrap samples including inactive days: −$69.07 to $28.98. This assumes independent sessions and holds scores fixed.

### Sensitivity checks
Each cost stress adds 1¢ per share round trip. Positive rows use only favorable prior-history scores.

| Scenario | Outcomes | Wins | Net |
|---|---:|---:|---:|
| Base stressed | 58 | 22 | −$45.05 |
| Base positive | 1 | 0 | −$5.27 |
| Trial stressed | 112 | 48 | −$75.75 |
| Trial positive | 4 | 1 | −$6.23 |

### Monthly net after costs

| Month | Base | Trial | Trial outcomes |
|---|---:|---:|---:|
| 2026-01 | $3.30 | $1.25 | 19 |
| 2026-02 | −$6.07 | −$13.66 | 16 |
| 2026-03 | −$16.75 | −$16.87 | 5 |
| 2026-04 | −$2.97 | −$2.46 | 9 |
| 2026-05 | −$23.35 | −$31.77 | 16 |
| 2026-06 | $2.10 | −$4.33 | 12 |
| 2026-07 | −$2.38 | −$8.92 | 14 |
| 2026-08 | −$2.72 | −$7.13 | 7 |
| 2026-09 | $12.78 | $15.53 | 7 |
| 2026-10 | $5.51 | $10.97 | 5 |
| 2026-11 | $0.00 | $6.33 | 2 |

### Coverage

| Reason | Base | Trial |
|---|---:|---:|
| ask outside limit | 92 | 29 |
| missing bar | 3 | 12 |
| missing prior | 26 | 26 |
| missing update | 28 | 28 |
| open outside limit | 1 | 1 |

The trial raises the limit only when the prior ask is exactly 1¢ higher and the bid is at or below the original limit. Share count falls to preserve planned risk and exposure.

Missing outcomes contribute zero to totals and are excluded from win counts. Quote checks approximate fills. The current symbol list and repeated use of these dates can bias results. New sessions are needed for independent validation.

