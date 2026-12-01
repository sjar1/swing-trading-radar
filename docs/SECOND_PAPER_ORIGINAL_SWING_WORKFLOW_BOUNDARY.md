# Original swing workflow dependency boundary — 2026-12-01

Source reviewed on `main`: `.github/workflows/intraday-watch.yml`, `intraday_execute.py`, and `alpaca_paper.py`.

- The existing scheduled `intraday-watch.yml` uses `ALPACA_API_KEY` / `ALPACA_API_SECRET` and runs `intraday_execute.py` and `alpaca_paper.py`. The latter is **PAPER order-capable**. Do not disable or modify this workflow as part of second-account testing.
- The inspected workflow steps do not reference `INTRADAY_DATABASE_URL` or Supabase credentials. The inspected two Python modules do not reference `psycopg`, Supabase, or a SQL database.
- The original workflow persists `docs/data/alpaca_paper.json` as a repository artifact. This is evidence for these inspected entry points only, **not** proof that all swing-related workflows or dependencies avoid Supabase.
- The new second-account modules use `INTRADAY_DATABASE_URL` and distinct `ALPACA_INTRADAY_*` secrets. They must remain isolated from the original workflow's credentials and order paths.
- The original scheduled swing workflow may still place PAPER orders; `INTRADAY_PAPER_ORDERS=0` does not disable it.

## Remaining production-safety gates
1. Audit other original swing workflows/imports for database usage and credential overlap.
2. Verify independently restored backup and source/provenance, not merely a second connection string.
3. Rehearse least-privilege roles in restored shared-project clone with actual production-shaped schema.
4. Run separate account-identity and risk-engine tests, followed by explicitly approved PAPER pilot.
5. No production Supabase DDL or new PAPER orders without specific approval.
