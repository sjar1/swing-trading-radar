# PAPER swing bracket overnight conversion — review only

Updated: 2026-12-01

## Confirmed broker evidence (2026-12-01 19:20 UTC)
- LUNR: 30 shares; filled buy bracket; held DAY stop $9.12; new DAY profit limit $18.72.
- RIOT: 21 shares; filled buy bracket; held DAY stop $16.70; new DAY profit limit $30.26.
- Ford: 14 shares; visible GTC sell stop $11.62.
- GRAB: 139 shares; visible GTC sell stop $2.65.

## Compatibility
- Alpaca documentation supports DAY and GTC on **new** bracket orders.
- Alpaca documentation explicitly supports PATCH on bracket limit_price and stop_price.
- General order replacement docs list time_in_force, but do not conclusively guarantee an in-place TIF conversion of a filled-entry bracket's two linked exits.
- A bracket exit cancellation can cancel its linked sibling. Do not cancel either exit independently without verifying broker behavior.
- A successful replace request is not proof the replacement became active. Verify order status after any approved change.

Documentation:
- https://docs.alpaca.markets/us/docs/orders-at-alpaca
- https://docs.alpaca.markets/us/reference/patchorderbyorderid-1

## Decision
BLOCKED: no unattended or speculative in-place TIF modification. No broker writes authorized by this document.

## Safeguarded manual migration plan (not executable authorization)
1. Obtain Alpaca confirmation of supported migration path for **filled-entry, DAY bracket exits**, including whether replacing TIF preserves both linked exits and OCO semantics.
2. Immediately before any action, GET PAPER account identity, positions, all relevant open orders and nested legs, current broker quotes, fills and replacement references. Halt on any difference from separately approved exact terms.
3. If an in-place modification is explicitly supported, request fresh user approval for exact order IDs, quantities, target and stop prices, TIF and steps.
4. Otherwise obtain broker-approved coordinated replacement procedure that prevents naked positions and duplicate sell orders; request separate explicit approval. Do not automatically cancel existing exits.
5. After any future approved action, re-query the broker and confirm both GTC exits, correct share coverage and linked order relationship. Halt and escalate on ambiguity.
6. Preserve 3:1 target planning, position cap and risk limits. Stop orders do not guarantee fill prices.

## Future-order code
Integration branch alpaca_paper.py changed new swing bracket payload to GTC. Regression test test_swing_bracket_gtc.py passed in GitHub Actions run 46725099861. Not merged to main. Existing broker orders unaffected.
