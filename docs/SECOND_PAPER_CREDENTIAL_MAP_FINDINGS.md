# Credential-map follow-up: shared PAPER workflow boundaries

GitHub Actions run [46737950270](https://github.com/sjar1/swing-trading-radar/actions/runs/46737950270) passed the offline mapping of 214 Python/workflow files.

## Confirmed from source
- `intraday-watch.yml` is a **scheduled, original-account** workflow. It uses `ALPACA_API_KEY`/`ALPACA_API_SECRET` and contains `python alpaca_paper.py`, an order-capable PAPER execution path. **Do not claim all PAPER order paths are disabled**; only second-account execution is held.
- `intraday-pilot-preflight.yml` references both sets of Alpaca credentials and `INTRADAY_DATABASE_URL`. It is manual, sets `INTRADAY_PAPER_ORDERS=0`, and runs `intraday_manual_preflight.py`. This is consistent with an identity-comparison preflight, but the checked-out feature branch script must be separately inspected before execution.
- `intraday-blocked-session-bootstrap.yml` references both Alpaca credential sets and the database, is manual, requires `INITIALIZE_BLOCKED_SESSION`, and invokes `intraday_guarded_blocked_bootstrap.py`. **It is explicitly write-capable for a blocked session**, even though trading is disabled. Do not run it under the current production migration hold.
- `intraday-shared-supabase-inventory.yml` has no broker credentials and is read-only.

## Next gates
1. Keep `intraday-blocked-session-bootstrap.yml` off-limits pending shared-project migration approval.
2. Inspect feature-branch preflight code and all indirect imports before treating it as provably read-only.
3. Confirm original swing workflow's actual storage model; JSON-based repository state does not prove an independent Supabase swing schema.
4. Verify shared Supabase backup and independent restore, then test real roles and grants on a clone.
5. Require explicit approval before any production schema writes or new second-account PAPER orders.
