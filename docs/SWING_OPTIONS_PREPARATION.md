# Swing Trading Radar — options module (PREPARATION ONLY)

Status: **disabled**. `swing_options_planner.py` is a standalone, standard-library-only, read-only proposal assessor. It is **not imported by** `alpaca_paper.py`, has no broker client, does not retrieve options chains or quotes, and cannot submit or modify orders. Existing stock positions, stock brackets, workflows and the separate intraday/day-trading system are unchanged.

## Agreed constraints

- Maximum options allocation: **10% of swing PAPER account equity**, including committed option premium/debit and outstanding options reservations.
- Single new trade theoretical maximum loss: **1% of account equity**.
- Aggregate stock + options risk reservation: **6% of account equity**, including open orders; no double counting.
- Defined-risk strategies for planning: long calls, long puts, bull call debit spreads. No uncovered short options.
- Preferred expirations: 30–60 calendar days.
- PAPER only; **no orders authorized**.
- The existing 3:1 reward-to-risk objective is not automatically applicable to every option structure; calculate it from option prices and planned exits before any future execution.

## Offline validation

Run `python -m unittest test_swing_options_planner.py`. This tests the disabled switch, allocation, single-trade risk, combined risk, DTE and unsupported strategies. These tests are not broker integration tests.

## Required before any future PAPER options execution

1. Confirm Alpaca PAPER account options approval, options market-data access, contract availability and broker order-class support (especially multi-leg spreads).
2. Obtain reliable option bid/ask, open interest and volume data; reject wide spreads, stale quotes, illiquid contracts and unsupported expirations.
3. Account for contract multiplier, commissions/fees, slippage, stock and option exposure, outstanding orders, option assignment/exercise and expiration risks.
4. Implement a **separate**, explicit approval-gated PAPER-only order adapter and protective exit/reconciliation logic. Preserve existing stock order paths and reject LIVE credentials.
5. Validate restart/idempotency, partial fills, rejected orders, stale data, corporate actions and end-of-day position handling.
6. Test on disposable PAPER scenarios, verify account separation, and obtain fresh explicit authorization before enabling any option order submission.

**Caution:** An options premium can be lost in full. A 10% allocation limit is not a 10% profit target, and planned maximum losses can be exceeded in unusual execution/assignment scenarios. This document does not indicate that options trading is active.

## Contract screening preparation (2026-12-02)

Added `swing_options_screen.py` with fail-closed checks for quote age (120 seconds), positive executable bid/ask, maximum 12% relative bid-ask spread, minimum 100 open-interest contracts, and minimum 10 contracts of reported volume. These are initial screening thresholds, not proof of fill quality or a recommendation to trade. It screens only single-leg purchased calls and puts; debit spreads require separate atomic multi-leg price and broker-order validation.

`test_swing_options_screen.py` exercises acceptable, stale, wide-spread, illiquid, mismatched and underpriced proposals. The isolated GitHub workflow now runs both offline suites. **CI completion and live broker options permissions have not been verified.** Neither module imports an Alpaca client or submits orders. Screening inputs are hypothetical until a verified read-only quote provider is integrated.

## Read-only broker permissions probe (2026-12-02)

Added `swing_options_capability_probe.py` and `test_swing_options_capability_probe.py`. The probe sends **GET /v2/account** to the hard-coded Alpaca PAPER endpoint and reports only sanitized options approval/trading levels and whether options buying-power metadata is present. It never prints the account ID, account number, credentials, balances, or position details. It does not submit, cancel, or modify orders.

A separate manual workflow `.github/workflows/swing-options-permission-check.yml` uses existing swing PAPER secrets in the `alpaca-paper-identity-probe` environment. It is **not scheduled** and has **not been dispatched**. It requires verification that the existing secrets correspond to the intended swing PAPER account; its output does not independently verify account identity. Offline regression tests cover sanitization and fail-closed unknown levels.

Next steps: run and verify offline CI; manually dispatch the GET-only permission workflow once ready; independently verify the returned account belongs to the intended swing PAPER account; evaluate options quote entitlements, data quality, and exit safety. **No automatic options orders are enabled.**

## Verified read-only PAPER options permissions — December 2, 2026

Manual GitHub Actions run: https://github.com/sjar1/swing-trading-radar/actions/runs/46912886003

- Branch: `integration/intraday-safe-port-20261201`, using the authorized protected environment.
- Workflow: **success**, all jobs/steps completed.
- Offline permission probe tests: **3 passed**.
- Sanitized GET-only PAPER account response: `account_status=ACTIVE`, `options_approved_level=3`, `options_trading_level=3`, `options_buying_power_available=true`.
- `orders_enabled=false`; **no options order placed**.

This verifies account permission metadata only. It does not verify option-chain market-data subscription/entitlements, tradable contract lookup, spreads/multi-leg order support, quote quality, assignment and expiration protections, or end-to-end order risk limits. Preserve options orders disabled and existing swing stock execution unchanged.

## Manual read-only options market-data diagnostic

Added `swing_options_market_data_probe.py` and `test_swing_options_market_data_probe.py` plus manual-only `.github/workflows/swing-options-market-data-check.yml` on both main and the environment-authorized `integration/intraday-safe-port-20261201` branch. Dispatch the workflow **from the integration branch**, not main, to respect environment protection. It uses the existing swing PAPER credentials to issue GET requests for active SPY option contracts expiring in 30–60 days and one sample option snapshot. Logs contain only counts, availability booleans and HTTP status; no account ID, secrets, contract symbol, quote price or order details. No options orders can be placed. A snapshot with quote fields is not proof of liquidity, freshness, or an options data subscription suitable for automated trading.

This diagnostic has **not yet been executed or validated against Alpaca's live responses**. Do not interpret an empty contract list, 403, 404 or missing quote as approval for trading. Continue to require explicit separate order authorization after contract selection, pricing, exits and risk integration are tested.

## Verified GET-only market-data result — 2026-12-02

Workflow run: https://github.com/sjar1/swing-trading-radar/actions/runs/46914419518 (branch `integration/intraday-safe-port-20261201`) completed **successfully**. Six offline diagnostic tests passed. The GET-only sample for SPY reported 100 active contracts in the first page, an additional pagination token, a returned option snapshot, bid/ask fields, a quote timestamp, and a latest trade field. `orders_enabled=false`; no orders were submitted. This **only validates availability of some contract metadata and sample quote fields**, not quote freshness, quote quality, broker multi-leg support, order placement, execution controls, portfolio risk accounting, or protective exits. Options execution remains DISABLED, and the 10% allocation limit remains unchanged.

## Liquidity sample validation — prepared, not run

Added `swing_options_liquidity_probe.py`, `test_swing_options_liquidity_probe.py` and the manual-only `swing-options-liquidity-check.yml` workflow on the environment-authorized integration branch. The probe issues GET requests for a single active SPY option sample in the 30–60 DTE window and checks quoted spread (max 12%), quote age (max 120 seconds), open interest (min 100), and daily volume (min 10). Missing values fail closed. Logs report only reason codes and booleans, not quotes, symbols, secrets or account identifiers. The sample is not a trading recommendation. It may fail for perfectly legitimate reasons, including stale quotes outside market hours or unavailable open-interest fields. This does not certify live execution or exit safety. **Not executed yet; options orders remain disabled.**

## Actual liquidity sample diagnostic — 2026-12-02

[GET-only workflow run 46916907665](https://github.com/sjar1/swing-trading-radar/actions/runs/46916907665) completed successfully from the allowed `integration/intraday-safe-port-20261201` branch. Five offline tests passed. The sampled SPY option was **not eligible for further review**. Diagnostic reason codes: `stale_quote`, `open_interest_unverified_or_low`; `open_interest_verified=false`, `volume_verified=true`, `quote_fresh=false`, `orders_enabled=false`. No wide-spread failure was reported. Do not infer that the option is liquid or that lack of an OI field means actual OI is low; the read-only input did not verify it. Reassess quotes during regular market hours and confirm the broker's open-interest field schema/alternate verified data source before enabling any options trading. Keep options execution disabled.

## Multi-contract read-only coverage audit — prepared, not yet run

Added `swing_options_coverage_audit.py`, `test_swing_options_coverage_audit.py`, and manual workflow `swing-options-coverage-audit.yml` on main and protected integration branch. The workflow samples up to five active SPY contracts in the 30–60 DTE range; prints only aggregate counts and fail-closed reason codes. It identifies whether the expected `open_interest` field exists in returned contract metadata and whether quotes are fresh, but **does not yet establish an alternative authoritative OI source**. A sample outside market hours may legitimately have stale quotes. The output does not establish execution readiness or options order authorization. Run manually on `integration/intraday-safe-port-20261201`. No options orders enabled.

## Verified five-contract read-only coverage audit — December 2, 2026

[GitHub Actions run 46917657166](https://github.com/sjar1/swing-trading-radar/actions/runs/46917657166) succeeded on the protected `integration/intraday-safe-port-20261201` branch. Ten offline tests passed. The audit returned five SPY contracts and five snapshots; all five contracts contained an `open_interest` field, but all five failed the current OI validator (`open_interest_unverified_or_low`). Three also failed the volume validator (`volume_unverified_or_low`). No stale-quote reasons were reported for these samples. Zero contracts qualified for further review, and `orders_enabled=false`. The current OI check accepts only a Python integer >=100; an Alpaca response could contain low values or numeric strings. We cannot infer which from aggregate logs. Investigate exact type and numeric-range categories using sanitized diagnostics, without revealing contract identifiers or relaxing limits. Existing stock and intraday order automation unchanged.

## Sanitized OI schema diagnostic — prepared, not yet run

Added `swing_options_oi_schema_probe.py`, `test_swing_options_oi_schema_probe.py`, and manual `swing-options-oi-schema-check.yml` on main and authorized integration branch. GET-only inspection of up to 100 active SPY options in the 30–60 DTE range. Reports **aggregate categories only** (missing/null/invalid/valid integer below or at least 100, and numeric-string equivalents), not raw values or contract identifiers. The existing validator is **unchanged** and continues to reject non-integer OI. Run the workflow manually from `integration/intraday-safe-port-20261201`; it has not been executed yet. If numeric strings >=100 are observed, assess a separately tested strict parser before any screener modification. If values are genuinely low, do not reduce the OI threshold merely to make trades. Options orders remain disabled.

## OI numeric-string schema verified and strict parser added — December 2, 2026

[GET-only diagnostic 46918266751](https://github.com/sjar1/swing-trading-radar/actions/runs/46918266751) succeeded. Out of the first 100 SPY contracts, 29 returned numeric-string open interest >=100, 44 returned numeric-string OI below 100, and 27 returned null. None had a native integer accepted by the previous validator. Added strict `swing_options_oi_parser.py` and tests; updated read-only `swing_options_liquidity_probe.py` and isolated `swing_options_screen.py` to accept only nonnegative native integers or ASCII whole-number strings, while retaining OI minimum of 100 and rejecting nulls, booleans, floats and malformed values. Updated the read-only coverage audit workflow to test parsing. **These changes have not yet been verified by a new GitHub Actions run.** No options orders enabled and no stock/day-trading order-flow changes.

## Corrected open-interest parser: first post-change coverage run — December 2, 2026

[GitHub Actions run 46919114895](https://github.com/sjar1/swing-trading-radar/actions/runs/46919114895) completed **successfully** from `integration/intraday-safe-port-20261201`. All 16 offline tests passed. The five sampled SPY options returned five snapshots, but none met the complete liquidity requirements: five had `open_interest_unverified_or_low`, three also `volume_unverified_or_low`; no quote freshness failure was reported. The parser's numeric-string handling passed offline tests, but this particular fixed first-five sample did not provide a positive live-contract pass. As the earlier 100-contract diagnostic found 29 numeric-string OI values >=100, prioritize broadening *read-only* sampling across active contracts before changing thresholds. Options orders remain disabled. Do not interpret workflow success as execution readiness.

## Expanded OI-qualified options coverage — prepared, awaiting run

The manual GET-only coverage audit now inspects the first page of up to 100 active SPY contracts in the 30–60 DTE range, strictly parses numeric-string OI, and samples up to 20 contracts **with OI >=100**. It fetches snapshots in batches of up to 10, summarizes rejection reasons and records first-page population and OI-qualified counts. This intentionally measures liquidity **conditional on OI qualification**, not the pass rate of all listed contracts. It does not paginate beyond the first 100, recommend trades, assess portfolio allocation, or place orders. Added regression tests for selection and bounds on both main and protected integration branch. **Not yet verified by GitHub Actions.** Continue to run only from `integration/intraday-safe-port-20261201`; options orders remain disabled.

## Expanded OI-qualified coverage audit verified — 2026-12-02

[GET-only GitHub Actions run 46919795851](https://github.com/sjar1/swing-trading-radar/actions/runs/46919795851) **succeeded** on `integration/intraday-safe-port-20261201`. Nineteen offline tests passed. On the first page of 100 active SPY contracts in the 30–60 DTE range, 29 met the existing open-interest threshold (>=100), and the audit selected 20 for further inspection. All 20 snapshots were returned. **Four of the 20 passed all current data/liquidity checks**; 12 failed quote freshness and 10 failed volume, with overlapping reasons. No other rejection reasons were reported in this run. The sample is OI-qualified and first-page-only, so the 4/20 result is not a market-wide eligibility rate. The workflow reports `market_session_not_verified=true` and `orders_enabled=false`. This is not a trade recommendation or execution-readiness validation. Continue fail-closed checks for market session, strategy fit, premium sizing, reserved risk, and exit controls before any future options execution. No options orders authorized or submitted.

## Bundled GET-only options planning audit — prepared, not yet run

Added `swing_options_planning_audit.py`, `test_swing_options_planning_audit.py`, and one manual workflow `swing-options-planning-audit.yml` on main and authorized integration branch. A single workflow runs six offline options test suites, then GETs PAPER account equity, the first page of up to 100 SPY option contracts (30–60 DTE), and snapshots for up to 20 OI-qualified samples. It aggregates the liquidity passes and checks **hypothetical one-contract long-call/put ask premium plus a $2 fee reserve** against standalone 1% trade risk, 10% options allocation and 6% aggregate risk caps. It intentionally **does not verify existing positions, pending reservations, combined risk, strategy signal, exit controls or actual broker fills**; thus `execution_ready=false` always. No symbols, quotes, account identifiers or equity amounts are logged. The workflow is GET-only and no options orders are authorized. Run once from `integration/intraday-safe-port-20261201` and share the run URL; this replaces several separate manual diagnostic interactions. Not yet executed.

## First combined planning audit failure and test-branch repair — December 2, 2026

[Workflow run 46920562692](https://github.com/sjar1/swing-trading-radar/actions/runs/46920562692) failed **before** GET-only market/account planning: 25 offline tests passed, but the integration branch lacked `test_swing_options_planner.py` and `test_swing_options_screen.py` (two `ModuleNotFoundError` import failures). Copied the existing main-branch versions of both offline test suites onto `integration/intraday-safe-port-20261201` without changing production stock/day trading files. The combined run has **not** been re-executed with the repair; its broker-data/planning outcome remains unknown. Read-only mode and options orders disabled. A single new manual run of `swing-options-planning-audit.yml` on integration branch will validate the repair and combined audit.

## Combined planning audit verified — December 2, 2026

[Run 46920804777](https://github.com/sjar1/swing-trading-radar/actions/runs/46920804777) **succeeded** on `integration/intraday-safe-port-20261201`. All 40 combined offline tests passed, confirming previous missing-test-file issue is repaired. GET-only PAPER account equity validated (not logged); on 20 OI-qualified SPY contracts, 3 passed liquidity, but **0** passed standalone hypothetical long-option premium budgeting. All three liquidity passes were rejected as `one_percent_risk_exceeded` under the 1% of equity maximum, including a $2 per-contract fee reserve. No portfolio positions/pending reservations/aggregate risk, strategy signals or exits were verified; `execution_ready=false`, `orders_enabled=false`. Do not lower risk thresholds merely to produce trades. Potential next read-only development: wider and more representative candidate selection, lower-premium instruments within original DTE/liquidity criteria, and explicit aggregate reservation/exit review before any PAPER options execution. No orders placed.

## Consolidated multi-page options and inventory audit — prepared, not yet run

Added `swing_options_bundled_audit.py` and five offline tests on main and the authorized integration branch. The existing **single** manual workflow `swing-options-planning-audit.yml` now runs seven test suites and one bundled GET-only audit. It scans up to three pages of 100 SPY contracts per page, retaining up to 20 OI-qualified contracts per page (60 maximum) for snapshots, liquidity and hypothetical one-contract premium-budget screening. It also retrieves PAPER account equity, open positions and up to 500 open orders to report **counts only** (no identifiers or amounts). Inventory retrieval is **not** proof of complete portfolio-risk reconciliation or order reservation: pagination, asset classifications, stop exposure, existing premium and fee reserves still need separate validated accounting. `portfolio_risk_verified=false`, `pending_order_reservations_verified=false`, `strategy_signal_verified=false`, `exit_controls_verified=false`, `execution_ready=false`, `orders_enabled=false`. This remains first-three-page discovery, not a market-wide or execution-ready assessment. **Not yet run**; execute the existing combined workflow once on `integration/intraday-safe-port-20261201`.

## Combined three-page options and inventory audit verified — 2026-12-02

[GET-only run 46921325894](https://github.com/sjar1/swing-trading-radar/actions/runs/46921325894) succeeded on `integration/intraday-safe-port-20261201`. **45/45 offline tests passed**. Scanned three pages of option contracts, selected **53** OI-qualified SPY contracts and evaluated their snapshots; **3** met liquidity criteria; **0** passed hypothetical one-contract premium budgeting. All 3 liquidity passes exceeded the existing 1%-of-equity single-trade risk cap. Additional contract pages remained unscanned. PAPER inventory GETs returned **4 open positions, 4 open orders, 0 option positions, 0 option orders** (aggregate only). These counts do not establish complete orders/positions reconciliation or portfolio risk, and the workflow explicitly reports `portfolio_risk_verified=false`, `pending_order_reservations_verified=false`, `market_session_verified=false`, `strategy_signal_verified=false`, `exit_controls_verified=false`, `execution_ready=false`, and `orders_enabled=false`. No options orders were placed. Next useful steps: identify quote/expiry distributions without exposing sensitive symbols or account balances; validate existing order reservations before any execution design. Preserve risk caps and no-options-orders safeguard.

## Next bundled read-only diagnostics — pending verification

The previous three-page audit selected only the first 20 OI-qualified contracts from each 100-contract page, inadvertently omitting additional qualifying candidates. Corrected selection to retain up to **60 unique OI-qualified contracts across up to three pages**, with a regression test for pages containing more than 20 qualifying contracts. Added sanitized aggregate classification of existing open order types (market/limit/stop/stop-limit/trailing/other) and count of orders missing asset classification. Open-orders GET remains limited to 500 entries, **not proven exhaustive**, and order-type counts are not a dollar risk reservation calculation. All execution-readiness and portfolio-risk verification flags remain false; options orders disabled. Two new tests added (expected 47 combined tests). These updates are committed on main and `integration/intraday-safe-port-20261201` but **have not yet passed a live Actions run**. Next user action: one manual combined options planning audit on the integration branch.

## Corrected 60-contract combined audit passed — December 2, 2026

[GitHub Actions run 46921803961](https://github.com/sjar1/swing-trading-radar/actions/runs/46921803961) **succeeded** on `integration/intraday-safe-port-20261201`; 47/47 offline tests passed. Scanned **60 OI-qualified SPY option contracts across two pages**, with additional pages unscanned. **26** met initial liquidity criteria and **3** met hypothetical standalone one-contract premium budget (including $2 reserved fees); the remaining 23 liquidity passes failed the 1% trade-risk check. PAPER portfolio inventory: **4 open positions**, **4 open orders** consisting of **2 limit, 2 stop**; **0 open option orders, 0 open option positions, 0 orders missing asset class**. Note counts alone do not establish effective risk reservations, and broker order pagination completeness remains unverified. `portfolio_risk_verified=false`, `pending_order_reservations_verified=false`, `strategy_signal_verified=false`, `exit_controls_verified=false`, `market_session_verified=false`, `execution_ready=false`, `orders_enabled=false`. Three contracts are hypothetical further-review candidates, not trading signals; no orders placed. Preserve current risk thresholds and stock-trading workflows unchanged.

## Bundled protective-stop diagnostics prepared — pending run

Added GET-only, aggregate protective-stop diagnostics to the existing bundled options planning audit, on main and `integration/intraday-safe-port-20261201`. For existing open PAPER positions and open orders, the audit counts stop/stop-limit/trailing-stop orders and flags stops with missing position matches, wrong side, invalid quantity, or quantity larger than the matched position. It reports whether the 500-open-order page limit was reached. It deliberately **does not** treat a matching stop as proof of effective protection: stop price, OCO/bracket relationships, duplicate stop reservations, fills, portfolio-wide exposure and pagination completeness are still unverified. `stop_price_risk_verified=false`, `portfolio_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`. Three offline regression tests added (expected 50 total). Not yet run; one manual invocation of the existing combined workflow on the integration branch will test all diagnostics. No options order endpoints added, and existing stock/day-trading workflows remain untouched.

## Bundled protective-stop diagnostic succeeded — 2026-12-02

[Run 46922269746](https://github.com/sjar1/swing-trading-radar/actions/runs/46922269746) **completed successfully** on `integration/intraday-safe-port-20261201` at commit `72e8c50fc0670b98a00dcf61aabed641ef89df9b`. All **50/50 offline tests passed**, and the live read-only audit succeeded. The audit selected **60 SPY contracts from 2 pages**, with later pages unscanned. **4** passed liquidity criteria; **0** passed standalone one-contract premium budget, as all four exceeded the 1% account-equity risk cap. PAPER inventory contained **4 open positions**, **4 open orders (2 limit, 2 stop)**, **0 option orders/positions**. Both stop orders matched a position and quantity/direction checks (`unmatched_or_oversized_stop_order_count=0`). This does **not** confirm stop price adequacy, bracket/OCO grouping, fills, aggregate dollar risk, or full order pagination; corresponding risk/readiness verification flags remain false. **No options orders placed**, `orders_enabled=false`, `execution_ready=false`. Previous audit had three hypothetical budget-qualified contracts; quote/selection conditions vary between runs, so no persistent candidate qualification is assumed.

## Fixed-stop price diagnostic extension — awaiting combined run

Added sanitized checks to the existing GET-only bundled options audit: count nonpositive/missing/nonfinite fixed stop prices; count fixed stops on the profit side of the original average entry price (an observation, **not** necessarily an error); count dynamic trailing stops whose protective dollar risk cannot be computed from a fixed trigger. These checks do not calculate total portfolio risk or approve options orders. Three new offline tests added; expected combined count **53**. Code updated on main and `integration/intraday-safe-port-20261201`, but **not yet verified by a GitHub Actions run**. Preserve existing stock workflows and options orders disabled. Next manual action: run the existing combined workflow on the integration branch, report Success or a failure link.

## Next consolidated risk-diagnostic batch — awaiting run

Added `swing_options_risk_diagnostic.py` and five offline tests to the existing combined GET-only audit on main and `integration/intraday-safe-port-20261201`. For a long equity position with exactly one matching full-quantity sell stop, valid positive entry and stop prices, the module computes a **simple entry-to-stop estimate** and flags if the sum exceeds 6% of account equity. Positions with missing, duplicate, partial, trailing or otherwise ambiguous stop protection are marked unpriced. This estimate **is not maximum loss**: gap risk, slippage, short positions, broker reservations, order nesting, unfilled/pending entries, fees, order pagination, existing option exposure, and strategy signals are not fully reconciled. `estimated_risk_is_complete=false`, `portfolio_risk_verified=false`, `pending_order_reservations_verified=false`, `execution_ready=false`, `orders_enabled=false`. Five new tests bring the expected combined count to **58**; not yet confirmed by CI. User can report just 'Success' on a green run, or send failure link. No options orders enabled; stock PAPER workflows untouched.

## Pending-order exposure diagnostic batch — pending CI verification

Added `swing_options_pending_diagnostic.py` with five offline tests and integrated it into the existing bundled GET-only options audit on main and `integration/intraday-safe-port-20261201`. Estimates aggregate remaining notional only for simple, ungrouped, long-equity buy-limit orders with valid quantity, filled quantity and limit price. Counts all other pending orders as unpriced rather than inferring broker reservations; flags when the limited notional estimate exceeds 10% of equity (a diagnostic comparison, **not** the options-allocation rule). Pending-order notional is **not** stop-to-entry risk or proof of cash reservation. `pending_order_reservations_verified=false`, `portfolio_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`; no order endpoints added. Expected combined suite **63 tests**, not yet run on GitHub Actions. User reports just Success on green, failure link otherwise.

## Read-only signal freshness diagnostics — awaiting CI

Added `swing_options_signal_diagnostic.py` and five offline tests, bundled into the existing GET-only workflow on main and `integration/intraday-safe-port-20261201`. Reads checked-out `docs/data/signals.json`, counts qualified directional stock signals and checks top-level `generated_at` within the prior 24 hours, rejecting future timestamps. The file may be stale relative to current trading conditions and does not establish SPY options direction, contract selection, or trade approval. Missing or malformed signal file fails closed. `options_signal_mapping_verified=false`, `strategy_signal_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined test count **68**, pending GitHub Actions verification. No options orders enabled and existing stock PAPER workflows unchanged.

## Options inventory exposure classification — pending combined run

Added `swing_options_exposure_diagnostic.py` with five tests to the same GET-only combined workflow on main and integration. Counts long option positions, short/unclassified option positions, pending option orders and exposures whose contract price units or broker reservations remain unverified. Deliberately does not infer option multiplier, position premium, buying-power reservation or spread offsets from ambiguous fields. `existing_options_allocation_verified=false`, `pending_order_reservations_verified=false`, `portfolio_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined suite **73 tests**, pending CI verification. No option order writes or stock PAPER workflow changes.

## Protective-stop quantity coverage reconciliation — awaiting CI

Added `swing_options_stop_coverage.py` and eight tests to the existing combined GET-only audit on main and `integration/intraday-safe-port-20261201`. Reconciles aggregate equity position quantities against open stop, stop-limit and trailing-stop quantities, distinguishing matched, partial, missing, oversized and ambiguous stop coverage, including short equity position buy stops. This is **quantity-only**: order linkage, OCO/bracket exclusivity, stop validity, execution guarantees, gaps, slippage, account-wide risk and pending reservations remain unverified. `stop_order_linkage_verified=false`, `stop_fills_guaranteed=false`, `portfolio_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined **81 tests**, pending GitHub Actions verification. Existing stock PAPER workflows unchanged.

## Open-order structure diagnostics — awaiting combined CI

Added `swing_options_order_structure.py` and eight tests to the existing consolidated GET-only options audit on main and integration. Reports aggregate counts of bracket/OCO/OTO orders, orders with nested legs, unknown structure, and repeated open-order IDs. These counts **do not** reconcile child order status, OCO exclusivity, or fully paginated open-order inventory; `nested_order_legs_fully_reconciled=false`, `order_linkage_verified=false`, `open_orders_completeness_verified=false`, `portfolio_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined suite **89 tests**, pending GitHub Actions verification. No stock PAPER workflow modifications.

## Live PAPER market-clock diagnostic — awaiting combined CI

Added `swing_options_market_clock.py` and seven offline tests to the existing consolidated GET-only options audit on main and integration. Calls Alpaca PAPER `/v2/clock` via GET, validates a timezone-aware timestamp no older than 120 seconds and a boolean open/closed status, and reports sanitized flags. A valid clock is not an options-session or contract-eligibility certification; `options_market_session_verified=false`, `execution_ready=false`, `orders_enabled=false`. Clock lookup failures degrade to unverified flags without placing orders. Expected combined suite **96 tests**, pending CI. Stock PAPER workflows unchanged.

## Open-order inventory completeness diagnostics — awaiting CI

Added `swing_options_inventory_completeness.py` and seven offline tests to the existing GET-only combined audit on main and integration. Counts missing/duplicate order IDs and missing order symbols; flags the 500-order page boundary. A short page does not certify completeness or snapshot consistency; `open_orders_completeness_verified=false`, `portfolio_inventory_snapshot_consistent=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined **103 tests**, pending GitHub Actions verification. No stock PAPER workflow changes.

## Inventory asset-class classification — awaiting combined CI

Added `swing_options_asset_class.py` and seven offline tests to the consolidated GET-only audit on main and integration. Reports missing/unrecognized asset classes for positions and open orders and separately counts crypto entries. Recognized classes (`us_equity`, `us_option`, `crypto`) do not certify options risk or trading eligibility; `asset_class_options_risk_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected combined suite **110 tests**, pending GitHub Actions verification. No stock PAPER workflow changes.

## Exact-underlying signal alignment — awaiting CI

Added `swing_options_signal_alignment.py` and eight offline tests to consolidated GET-only audit on main and integration. Checks whether stock signals in `docs/data/signals.json` exactly match the options discovery underlying (currently SPY), were generated within the past 24 hours, and have `qualified=true` with a supported stock strategy. Watch-only, stale, future-dated, and unrelated-ticker signals do not count. Even qualified exact-underlying stock signals cannot certify options contract selection or call/put direction: `option_direction_from_stock_signal_verified=false`, `option_contract_signal_mapping_verified=false`, `strategy_signal_verified=false`, `execution_ready=false`, `orders_enabled=false`. Expected **118 tests**, pending GitHub Actions verification. No stock PAPER workflow changes.

## Consolidated safeguards batch — awaiting single CI run

Instead of one test run per small change, the combined manual GET-only audit now includes three new checks from `swing_options_batch_safeguards.py`: (1) partial/invalid/zero remaining open-order quantities; (2) contract type, expiry, 30–60 DTE, exact underlying and standard contract multiplier fields, all diagnostic-only; and (3) a fail-closed readiness blocker summary across eight independent risk gates. Eight additional offline workflow invariant tests check disabled order environment variables, manual trigger, read-only permissions and conservative output sequencing. **26 new tests**, expected combined suite **144 tests**, pending a single manual GitHub Actions run. `execution_ready=false`, `orders_enabled=false` remain hard-coded. Risk verification, reservation reconciliation, options signal direction and execution approval remain outstanding. No stock PAPER workflows were changed.

## Consolidated data-quality and audit-clock batch — awaiting one CI run

After the previously reported 144-test success, added 23 more offline tests and integrated two further read-only diagnostics: options snapshot presence, quote validity/crossed markets, stale/future/naive timestamps; and PAPER position symbol/quantity/entry data quality. Fixed hypothetical premium screening to use the *same supplied audit timestamp* as other liquidity/DTE checks rather than independently consulting wall-clock time; added deterministic tests for 29/30/60/61 DTE boundaries and invalid audit clocks. **Expected 167 tests**, pending a single combined GitHub Actions run. All outputs remain diagnostics, never authorization; `execution_ready=false`, `orders_enabled=false`. No options orders or stock PAPER workflow changes.

## Partial-fill stop reconciliation — pending consolidated CI

After user-reported success of the previous 167-test suite, corrected the read-only stop-coverage diagnostic to use remaining stop quantity (`qty - filled_qty`) rather than original order quantity. It now treats fully filled yet still-open stop records, overfills, invalid quantities, mismatched asset classes, duplicate position symbols, nested/grouped/parent-linked orders as ambiguous rather than certified coverage. Added 15 offline regression tests, bringing the **expected combined suite to 182 tests**. Existing stock PAPER workflows are untouched; all options execution gates remain disabled. A matched quantity is not verified linkage or guaranteed exit.

## Conservative stock risk estimate reconciliation — pending one CI run

Following user-confirmed success of 182 expected tests, improved `swing_options_risk_diagnostic.py`: entry-to-stop estimates now require a unique long-equity position, exactly one simple ungrouped/unlinked fixed sell-stop, valid price below entry, and stop **remaining quantity** (`qty - filled_qty`) equal to the current position. Ambiguous, partial, overfilled, profit-side, nested, duplicate, short, and stop-limit records are unpriced rather than treated as a complete estimate. Added 18 offline regression tests, **200 expected tests total**. All estimates remain illustrative; gap risk, slippage, order linkage, pending reservations and portfolio risk are not certified. Options orders disabled and existing stock PAPER workflows unchanged. Awaiting one consolidated GitHub Actions run.

## Open-order integrity and position overlap batch — pending consolidated CI

Following user-reported success of 200 expected tests, added `swing_options_order_integrity.py` with fail-closed diagnostics for unexpected statuses in the GET `status=open` response, missing/unknown side and time-in-force, invalid limit/stop prices, grouped/linked orders, buy orders overlapping current stock positions and sell orders lacking a visible stock position. These are warnings, not conclusions about broker reservations or validity: a sell order without a visible position could be a valid opening short or an inventory timing difference. Added **23 offline tests** to the existing single workflow, **223 expected tests total**. Both branches updated; all options execution remains disabled and existing stock PAPER workflows untouched. Awaiting one combined run.

## Stock signal feed integrity batch — pending one consolidated CI run

Following user-reported success of 223 expected tests, added `swing_options_signal_feed_quality.py` and **20 regression tests**. The GET-only options audit now counts malformed/duplicate ticker records, missing/nonpositive prices, malformed/future signal dates, qualified signals with unsupported strategies, and exact-underlying stock signal rows. This diagnostic uses the existing `docs/data/signals.json` schema (`generated_at`, `signals`, `ticker`, `date`, `price`, `qualified`, `strategy`) and never infers options direction or approves orders. **243 expected tests** in the single manual workflow; pending CI confirmation. Existing stock PAPER workflows untouched; options orders disabled.

## Bounded discovery coverage — pending consolidated CI

After user-reported success of the 243-test suite, added read-only discovery completeness checks. Counts missing/duplicate contract symbols, requested contracts lacking snapshots, unexpected snapshot keys, and whether more contract pages were indicated; explicitly refuses to certify the options universe as complete. Added account timestamp quality reporting that does not mistake account creation time for fresh account data. Added **17 offline tests**, bringing the **expected combined suite to 260 tests**. The bounded GET-only audit and options execution-disabled safeguards remain unchanged. One manual CI run pending.

## Timezone-safe quote validation — pending one CI run

Following user-reported success of the 260-test suite, corrected the read-only liquidity probe to fail closed on missing/naive audit timestamps and naive quote timestamps, and to normalize timezone-aware quote and audit timestamps to UTC before comparing quote age. Added **20 offline regression tests** for UTC/Z, offset-aware timestamps, stale/future/naive/malformed quote timestamps, missing bid/ask, crossed markets, zero quotes, and malformed volume. **280 expected tests** in the single manual workflow, pending verification. Options orders disabled and existing stock PAPER workflows unchanged.
