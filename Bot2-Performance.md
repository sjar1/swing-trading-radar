# Bot 2 · Day Trader
### Historical validation · Research only
2026-01-02 through 2026-11-30 · 220 sessions · 208 candidates

Simulated outcomes after modeled costs. Candidates are evaluated independently before profitability filtering. Totals do not represent account returns.

| Entry | Outcomes | Wins | Net |
|---|---:|---:|---:|
| Original | 58 | 24 | −$30.55 |
| +1¢ eligible | 112 | 51 | −$51.06 |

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

