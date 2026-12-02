# PAPER options execution — design phase, no order submission

Status: **development only; options orders disabled**. The read-only audit phase was accepted based on the successful 280-test run (GitHub Actions 46929381120).

## Implemented in first execution-preparation block
- Pure, offline policy evaluator `swing_options_paper_preflight.py` (no Alpaca imports, HTTP requests, or order endpoints).
- Fail-closed PAPER-only, buy-to-open, limit-order, standard 100-share multiplier, whole-contract, 30–60 DTE validation.
- Requires positive account equity, explicitly verified contract and quote, verified exit plan, complete inventory and verified portfolio risk. Rejects unknown exposure.
- Illustrative caps: 1% equity single-trade premium, 10% equity combined options premium allocation including pending orders, 6% equity combined risk including proposed premium.
- Even a hypothetically eligible intent returns `orders_enabled=false` and `execution_ready=false`. This policy is not broker authorization and must not be used alone to enable trading.
- 27 offline unit tests added to the existing combined CI suite (307 expected total); not yet run or independently verified.

## Critical blockers before ANY PAPER order
1. Implement broker-side eligibility and options approval checks; reconcile available buying power and existing option inventory, fills, open orders and pending reservations.
2. Define exit handling including partially filled contracts, cancel/replace races, restart recovery, expiration and assignment risks.
3. Provide independent kill switch, maximum order count and frequency, idempotent client order IDs, dry-run logs, and an explicit authorization boundary.
4. Confirm actual option contract multiplier and supported order types using broker response; current policy intentionally rejects nonstandard multipliers.
5. Require explicit user review and approval of the final PAPER-only configuration. Live orders and production migrations are excluded.

The existing stock PAPER execution workflows are unchanged. No new scheduled workflow or order-submitting code has been created.

## Second development block — lifecycle reconciliation (2026-12-02)
- Added `swing_options_paper_lifecycle.py`: offline, fail-closed diagnostics for option position/order quantities, partial fills, duplicate IDs, unresolved cancel/replace transitions, conflicting buys and sells, excessive exits, and ambiguous multiple active orders.
- Added 23 unit tests and registered them in the existing combined CI workflow. Total expected offline suite: **330** tests; the newly added 50 tests have **not yet been independently verified in CI**.
- Does not call broker endpoints, cancel orders, or submit orders. Does not certify actual bracket/OCO linkage or exit protection. These require broker-side reconciliation and a separate execution implementation.
- No activation or authorization changes.

## Third development block — integrated offline dry-run (2026-12-02)
- Added `swing_options_paper_dry_run.py`, a pure offline orchestration gate combining preflight, lifecycle reconciliation and explicit control checks. No network, brokerage mutations, order submission, cancellation or replacement.
- Added 21 offline tests to the consolidated workflow (351 expected total; 71 newly added tests are still **unverified in CI**).
- Requires caller-provided evidence for PAPER options approval, quote entitlement, buying power, market session, inventory freshness (<=60 seconds), exit automation, restart recovery, daily cap, idempotency and stock-workflow isolation.
- **Important:** These caller-provided booleans are placeholders, not authenticated brokerage evidence. A hypothetical all-true dry-run does not establish real eligibility. No runtime wiring currently generates or verifies these claims.
- Always returns `orders_enabled=false` and `execution_ready=false`; never grants authority to execute.
- Next useful work is evidence-backed broker integration, realistic failure-injection testing and one consolidated CI validation, not more isolated test-count increments.

## Fourth block — read-only Alpaca PAPER broker evidence (2026-12-02)
- User confirmed PAPER options trading level 3 and that existing GitHub PAPER API secrets remain present. Runtime API evidence is still required to verify the account's actual approved and effective options levels.
- Added `swing_options_paper_broker_evidence.py` and 17 offline tests. It uses the existing `get_json` GET-only transport and PAPER API hostname. Fetches `/v2/account`, `/v2/account/configurations`, `/v2/positions`, and `/v2/orders?status=open&limit=500`.
- Validates account status, trading blocks, effective/approved/configured options level, equity and options buying power. Outputs only aggregate booleans/counts and options levels, not credentials, account IDs, symbols, positions or order details.
- Integrated the evidence script as an additional GET-only step in the existing manual audit workflow on main and integration branch. Expected offline tests: **368**; the new tests and live evidence step have not yet been run/verified.
- Explicitly does **not** certify inventory completeness, portfolio risk, market-data entitlements, protective exits, or execution readiness. The returned raw data is only in memory and is not wired into order submission or the earlier hypothetical dry-run flags.
- No new API secrets, write scopes, scheduled workflow or order submission. Options execution remains off. A single consolidated workflow run is the next useful acceptance test, followed by inspection of sanitized evidence output.

## Broker evidence verification and targeted correction — 2026-12-02
- Inspected workflow run https://github.com/sjar1/swing-trading-radar/actions/runs/46931813593 on the integration branch: **368 tests OK**, GET-only bounded options audit successful, GET-only PAPER account evidence step successful.
- Broker reported `options_approved_level=3`, `options_trading_level=3`, options buying power available, 4 stock positions, 4 open orders, no option positions or orders.
- The original summary reported `max_options_trading_level=null` and also `account_active_and_unblocked=false`. The second value was a derived **aggregate validity** flag, not an independent observation of a broker trading block. The initial validator incorrectly conflated missing optional config maximum with actual account restrictions.
- Updated account diagnostics to report `account_active_and_unblocked` independently from level/buying-power validation. The broker-reported effective level is separately verified against the broker-reported approved level; missing optional `max_options_trading_level` remains explicitly **unverified**, not silently inferred. Any actual account restriction, missing `suspend_trade` response, inconsistent reported levels, or missing critical account data still fails closed.
- Added 5 targeted offline regression tests; expected combined suite now **373**, with the final 5 **not yet CI-verified**.
- No options orders are enabled. No stock trading logic changed. The broker snapshot still does **not** certify complete order inventory, risk reservations, protection, assignment controls, fresh quotes, or execution readiness.

## Additional broker-evidence regression tests — 2026-12-02
- Added 14 fail-closed unit tests to `test_swing_options_paper_broker_evidence.py` on main and integration branches, without changing any order-execution code.
- Coverage: missing status and block flags; zero equity; infinite or negative buying power; unknown options level; 500-order page boundary; malformed position/order records; mixed equity/option inventory; missing account/configuration responses; interrupted broker GET request.
- Expected combined suite: **387** tests (368 previously passed + 5 validator-correction tests + 14 new tests). The last 19 tests have not yet been verified in CI.
- Keep PAPER options orders disabled. This test expansion does not resolve complete order pagination, linked stock stops, portfolio risk reservations, or protective options exit automation.

## Fifth block — read-only portfolio exposure reconciliation (2026-12-02)
- Last independently verified CI run: 46932434376, 387 tests passed; account level 3 and active/unblocked verified.
- Added `swing_options_paper_portfolio_reconciliation.py`, an offline fail-closed exposure diagnostic. It calculates conservative entry-premium estimates for long standard-multiplier options, pending limit-buy reservations for options and stocks, checks duplicate orders/positions, invalid quantities, cancel/replace transitions, short options and 10% options allocation.
- Added 18 offline tests and wired the diagnostic into the existing GET-only broker evidence report. It reports explicit blockers when full inventory, linked orders, unit consistency, or protective exits cannot be verified. Pending market buys remain unpriced and blocking; stop orders are not assumed to be protective without verification.
- Added tests to the consolidated CI workflow on both branches. **Expected 405 tests; new 18 tests and live diagnostic output not yet independently validated.**
- This diagnostic does not compute or certify total portfolio maximum loss, infer options exit protection, reconcile linked stock stops, or establish order inventory completeness. No execution wiring, orders, cancellations, or migrations. Options execution remains disabled.

## Sixth block — linked protective-stop evidence (2026-12-02)
- Verified prior GitHub run 46932715488: 405 tests passed. PAPER account active and options level 3. No options orders enabled.
- Added `swing_options_paper_linked_protection.py` with 18 offline regression tests, mirrored on main and integration branches.
- Diagnoses stock position quantity versus active simple stop remaining quantity; mismatched side/asset class, orphan stops, partial fills, missing trigger price, trailing stops, multiple stops, bracket/OCO/OTO linkage, and malformed nested legs. Even exact matching simple stop quantities **never certify** protective coverage or fills.
- Wired the report into the existing GET-only PAPER account evidence and consolidated workflow. Expected suite **423 tests**, not yet independently verified in CI.
- Future work: authoritative linked-order and nested-leg inventory retrieval, consistent snapshot/freshness checks, protective exit coverage, total maximum loss estimates, and reconciliation of pending reservations. All execution gates remain off; no broker mutations.

## Seventh block — nested GET-only linked-order inspection (2026-12-02)
- Prior CI run 46933046138 independently verified 423 tests passing; flat broker response reported 2 linked orders and 3 stock positions without identifiable simple stops. This is **not** evidence that all positions are unprotected.
- Updated GET-only broker order query to include `nested=true`, and added `swing_options_paper_nested_orders.py` with bounded child-leg traversal (depth <= 8, <= 100 children per node), duplicate-ID, malformed nested payload, active stop quantity and linkage diagnostics.
- Added 16 new offline tests and extended existing broker evidence test to assert `nested=true` and fail-closed exit coverage. Expected combined suite **439 tests**, pending independent CI validation.
- Report child-order counts and observed stop candidates without symbols, account IDs, or credentials. Nested stop observations do **not** prove position linkage, stop activation, stop fills, or full inventory coverage; options orders remain disabled.
- Next: broker-verified linked order-to-position reconciliation and account snapshot consistency, then portfolio maximum-loss estimates with uncertainty explicit.

## Eighth block — individual linked-order GET follow-up (2026-12-02)
- Last verified CI run 46933344257: 439 tests passed. Two linked root orders returned without nested child legs even with `nested=true` in list endpoint.
- Added `swing_options_paper_individual_orders.py` and 12 offline tests. For at most ten linked candidates with valid UUID order IDs, issues GET `/v2/orders/{id}?nested=true`, validates returned ID/symbol/side, and inspects nested children. Exceptions are fail-closed diagnostic blockers. No account identifiers, symbols or order IDs are printed.
- Added bounded individual-order summary to PAPER broker evidence and tests to consolidated workflow on main and integration. Expected **451 tests**, pending CI validation.
- This is evidence gathering, not a claim that protective linkage, maximum portfolio loss, or inventory completeness has been verified. No POST/PATCH/DELETE, stock workflow modifications, or options order enabling.

## Ninth block — conservative position-level stop-trigger loss (2026-12-02)
- Prior GitHub run 46933537862 verified 451 tests passing; 2/2 individual linked-order GET requests succeeded but returned no nested child orders.
- Added `swing_options_paper_position_risk.py` and 16 tests, integrated into GET-only PAPER evidence and the consolidated audit on main and integration branches. Expected suite **467 tests**, pending CI validation.
- For unambiguous active simple fixed-price stop orders only, compares remaining stop quantity and side with stock position, and calculates indicative loss at the trigger from average entry price. Linked, trailing, multiple, malformed, partial/mismatched or absent stops remain unestimated.
- Even when a trigger-based estimate exists, `stock_maximum_loss_certified` stays false: gaps, slippage, unfilled exits, other pending orders, inventory consistency and options exposure are not captured. Never use the estimate to authorize trades.
- No broker writes, options execution, production migrations, or stock trading workflow modifications.

## Tenth block — stock order role classification (2026-12-02)
- Previous CI run 46933809450: 467 tests passed. Three stock positions had unestimated exposure; two linked orders lacked child legs even after individual GETs.
- Added `swing_options_paper_order_roles.py` with 16 offline tests, wired to the GET-only PAPER account evidence and consolidated workflow on main and integration. Expected **483 tests**, pending CI.
- Separates entry candidates, stop candidates, limit exit candidates, other exits, ambiguous stock orders and non-stock orders using position direction, order side, status and quantity. Linked order roles and stop coverage remain unverified. No symbols/IDs printed.
- This classification does not certify profits, stops, inventory completeness, maximum loss, or options execution readiness. No stock trading workflow modifications or broker writes.

## Eleventh block — aggregate position-to-order coverage matrix (2026-12-02)
- Prior CI run 46934236140: 483 tests passed; three stock positions, three open orders, one stop candidate, two limit exit candidates; linked order coverage remains unresolved.
- Added `swing_options_paper_coverage_matrix.py` and 16 offline tests, integrated into GET-only PAPER evidence and consolidated workflow on main and integration. Expected **499 tests**, pending CI validation.
- Aggregate, privacy-safe counts: positions with stop/limit candidates, absent stop candidates, insufficient candidate stop quantity, overlapping exit quantity, linked exit uncertainty, malformed quantities, and orphan sell orders. These are diagnostics only; not protective coverage certification.
- No broker writes, options order enabling, stock workflow changes, or production migrations.

## Twelfth block — protective-exit integrity (2026-12-02)
- Last CI run 46941652050: 499 tests passed; 3 positions, 1 stop candidate, 2 profit exit candidates, 2 positions without visible stops, and 3 unresolved linked exit relationships.
- Added `swing_options_paper_exit_integrity.py` and 17 offline tests; integrated into the read-only PAPER broker evidence and consolidated audit on main and integration. Expected **516 tests**, pending CI validation.
- Reports aggregate stop-candidate absence, invalid/missing triggers, insufficient/excess remaining stop quantities, multiple stops, overlapping exits, linked exit uncertainty, stop-limit nonfill risk, and trailing stop dynamic trigger uncertainty. No symbol, order ID or account identifier output.
- No protective coverage or maximum-loss certification, options orders remain disabled, and no stock trading workflow, broker order or production database modification.
