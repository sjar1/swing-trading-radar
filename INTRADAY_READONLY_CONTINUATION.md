# Post-success read-only diagnostic evidence (2026-12-01)

Workflow [46667631788](https://github.com/sjar1/swing-trading-radar/actions/runs/46667631788) completed successfully on the main-triggered workflow, but **checked out the intraday feature branch**.

Observed aggregate-only result:
- Account identity matched the expected Alpaca PAPER identifier.
- One-hour UTC history window exhausted; 0 fills, 0 orders, 0 open orders, 0 positions observed in this snapshot.
- 0 broker writes; execution and entries disabled.
- Restart still blocked: history not certified and position attribution not certified.
- Dedicated-account usage, complete account lifetime, and a working reconciliation heartbeat were **not proven**.

A passing workflow is *only* evidence the diagnostic ran correctly, not approval to trade. In particular, an empty bounded activity window cannot prove that a dedicated account has never had trades or that durable state and broker positions correspond.

## Next gates (do not enable PAPER writes until independently evidenced)

1. Run bounded backfill and inspect incomplete pagination, order-history limits, and account lifetime start; never infer lifetime completeness from a short interval.
2. Reconcile broker order/fill identifiers against the durable Supabase journal, including partial fills, bracket children, and prior open orders; refuse ownership by symbol alone.
3. Establish a deployed, durable monitor heartbeat and independent outage handling; Actions scheduling alone is insufficient.
4. Independently validate cancellation, closure, protective stop ownership, unknown-response recovery, and GRAB protection.
5. Keep the single-order pilot certification gate fail-closed until each implementation and broker-side evidence check is complete.

The `intraday_paper_evidence_report.py` utility is an offline, **aggregate-only**, fail-closed interpreter. Pipe the sanitized JSON diagnostic result to it; it never invokes Alpaca or Supabase and cannot authorize order submission.

```bash
python -m unittest -v test_intraday_paper_evidence_report.py
python intraday_paper_evidence_report.py < sanitized_readonly_diagnostic.json
```

Never pipe unsanitized credentials, account IDs, or full order/fill responses into logs.
