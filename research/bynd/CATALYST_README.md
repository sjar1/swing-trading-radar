# BYND catalyst acceleration research — December 2026

**Read-only personal research. No trading orders, broker execution, or Bot 1/Bot 2 integration.**

## Event basis
FTSE Russell December 2026 reconstitution effective after the US close on **2026-12-11**.
BYND is reported as a proposed Russell **Microcap** addition. Verify final membership on the official FTSE Russell list; never assume index-related buying or a squeeze is certain.

## Research modules
- `catalyst_pre_event.py`: completed-session pre-event evidence, available during Dec 7–10. Never uses future rows for an as-of observation.
- `catalyst_event_study.py`: retrospective event-day analysis; requires the event session to be present. Do **not** interpret its flags as a real-time forecast.
- `test_catalyst_pre_event.py` and `test_catalyst_event_study.py`: offline synthetic tests.

## Data contract
Supply a CSV with `date,open,high,low,close,volume`, one completed US market session per row, chronologically consistent **split-adjusted** units. No partial-session row should be treated as a completed day.

```sh
python -m unittest discover -s research/bynd -p 'test_catalyst*.py'
python research/bynd/catalyst_pre_event.py --daily-csv /path/to/bynd_daily.csv --event-date 2026-12-11 --as-of 2026-12-04
```

Optional historical comparison: `--historical-events-csv /path/to/events.csv`, containing `event_date`. Include multiple independently identified historical events rather than selecting only winners.

## Gates before dashboard publication
1. Verify historical data provenance, corporate-action adjustment, full-day completeness and holiday calendar.
2. Run unit tests and record actual results.
3. Compare events chronologically with an out-of-sample holdout and negative controls.
4. Publish read-only JSON alongside explicit source timestamps and quality warnings.
5. Label all heuristic signals as **unvalidated**, not probabilities.

This branch has no deployment integration for the catalyst module yet. A completed event study cannot run before December 11 closes.
