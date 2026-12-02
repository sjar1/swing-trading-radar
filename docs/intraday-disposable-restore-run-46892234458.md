# Restricted reader disposable restore — failed run 46892234458

- URL: https://github.com/sjar1/swing-trading-radar/actions/runs/46892234458
- Source counts and restricted-reader identity checks advanced beyond their guards.
- Failure occurred during restricted-reader `pg_dump`, with raw stderr intentionally withheld. **Exact error not established from the logs.**
- Read-only Supabase catalog check confirmed `intraday_audit_reader` lacks both SELECT and USAGE on two sequences: `intraday_paper.equity_samples_id_seq` and `intraday_paper.order_events_id_seq`. Missing sequence read privileges are a plausible export blocker.
- Rehearsal updated in commit `5504a19ad08d27283683052d3cd73849bac1c2d7` to exclude sequence data for exactly those two sequences, improve sanitized error categorization, and label a pass as **table-row-count parity only**.
- No production grants, RLS policies, data, backup uploads, or Alpaca orders were changed by this repair.
- **Still required for a complete production backup:** include and verify sequence state, exact schema/integrity checks, independent key recovery, encrypted retained artifact authorization, and off-platform recovery considerations. Do not certify disaster recovery based on a successful table-only rehearsal.
