# PAPER protective-order incident review (2026-12-02)

**Status:** OPEN / READ ONLY. No changes to order execution are authorized by this document.

## Confirmed code facts
- `alpaca_paper.py` constructs stock entry limit bracket orders with `time_in_force: day`. The stop and take-profit legs are included in the entry bracket payload. This is not a verified overnight GTC protection design.
- The execution loop checks existing position risk before opening more positions; an unverified existing position stops additional buys.
- The execution path submits the bracket via POST, then retrieves positions and entry metadata. It does not require an independent broker-verified post-fill GTC stop match before considering the entry path complete.
- The normal Trading Radar and intraday workflows invoke `alpaca_paper.py`, which can submit PAPER orders. Do not use those workflows to test read-only reconciliation.
- The dedicated history collector uses GET requests to the PAPER endpoint only. Its history is explicitly **not certified complete**.

## Evidence and open questions
- The 2026-12-02 read-only workflow reported 5 positions, 19 orders, 1 visible stop and 4 positions without a visible stop (prior classifier). This is not a current live protection guarantee.
- The user's broker screenshots showed canceled stops and expired targets. Their cancellation reasons and initiators are not yet established.
- A historical canceled stop does not itself prove there is no *new* current stop; similarly, an open sell limit is not a protective stop.
- Need to inspect broker order `status`, `time_in_force`, `order_class`, `parent_order_id`, `legs`, `created_at`, `submitted_at`, `expired_at`, `canceled_at`, `replaced_at`, `filled_qty` and order-event evidence where available. Do not publish raw broker order/account identifiers.

## Safe validation sequence
1. Run offline synthetic stop tests on the safety branch.
2. After code review, run the dedicated GET-only PAPER broker check on the safety branch and inspect per-ticker categorical findings. The read-only workflow prints ticker diagnostics; it does not place orders.
3. Compare actual open orders with positions and the historical stop/target lifecycle. Any stale, incomplete, held, DAY, invalid, or insufficient stop is **unverified**.
4. Separately design a GTC bracket policy and verify Alpaca support for stock bracket TIF, parent/child state transitions, partial fills, and cancel behavior using offline fixtures. No live submission for this validation.
5. Before enabling any new orders, require a broker-verified post-fill protective stop and a fail-closed response to ambiguous outcomes. A POST timeout must not be blindly retried.
6. Do not switch the current live execution code from DAY to GTC or enable any automatic sell/cancel/replace behavior without the user's explicit approval.

## Known configuration discrepancy
`NEW_ENTRY_REWARD_RISK = 2.0` in `alpaca_paper.py`, while the user's stated preferred risk/reward target was 3:1. Preserve current configuration until the discrepancy is explicitly resolved. Do not silently change trading strategy parameters.

## Confidentiality
Do not commit raw broker snapshots, credentials, account IDs, order IDs, or account balances. Only commit synthetic tests and generic diagnostic logic.


## Fresh read-only broker audit: 2026-12-02 21:58 UTC

Source: [GitHub Actions run 46980009019](https://github.com/sjar1/swing-trading-radar/actions/runs/46980009019), completed successfully on the isolated safety branch. This is a point-in-time PAPER broker observation, not a persistent guarantee of stop coverage.

- 5 positions, 19 order records; snapshot was fresh when collected.
- **GRAB:** one visible active GTC stop matching the current position quantity under the advisory classifier; historical terminal stop and expired target also observed. `protective_stop_verified=false`.
- **LUNR, NU, SNAP, WULF:** no active stop visible in retrieved orders. Each has historical terminal stop and expired target findings. `protective_stop_verified=false`.
- `visible_gtc_stop_count=1`, `stop_review_count=4`; `history_complete=false` for all.
- Workflow asserts PAPER-only, runs synthetic tests, and uses GET-only collector. Reported `orders_submitted=0`, `orders_cancelled=0`, `automatic_selling_enabled=false`.

**Risk decision:** Treat all five as *not broker-certified protected*. Four have no visible active stop and merit urgent manual review in Alpaca PAPER. Do not automatically place, cancel, replace, or enable protective orders based on this report. Do not infer the reason or actor behind historical cancellations from status alone.

**Follow-up evidence needed:** independent verification of live open orders, stop remaining quantities and order linkage, broker history completeness, and the exact order-event sequence for cancellations/expirations. No live order mutations authorized.
