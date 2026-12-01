Subject: Alpaca PAPER API — supported conversion of filled-entry DAY bracket exits to GTC

Hello Alpaca Support,

We have two PAPER equity positions entered through bracket buy orders. Both entry parents are filled, while their take-profit and stop-loss exit legs remain linked with time_in_force=day. We want to preserve the OCO relationship, stop and take-profit prices, and quantities, but obtain GTC persistence for the exit legs.

Examples (PAPER account; no credentials or account identifiers):
- LUNR: 30 shares, held stop-loss $9.12, take-profit limit $18.72.
- RIOT: 21 shares, held stop-loss $16.70, take-profit limit $30.26.

Could you please confirm:
1. Is PATCH /v2/orders/{order_id} with time_in_force=gtc supported on a held stop-loss leg or its paired take-profit leg after the entry parent has filled?
2. If so, which order ID should be patched, and will that update both linked exit legs while preserving their OCO relationship and prices?
3. If in-place TIF replacement is unsupported, what broker-supported procedure can convert the exits to GTC with minimal uncovered time and without duplicate sell orders or loss of the take-profit target?
4. Are held DAY stop legs automatically expired/canceled after regular market close, or can they persist across sessions? Which response statuses/fields reliably confirm their overnight protection?
5. Is a GTC OCO sell order supported for an already-held position, and does cancellation of one existing bracket exit necessarily cancel its sibling?
6. Can the proposed procedure be safely validated in the PAPER environment before using it on these positions?

Please provide an API documentation reference or supported sequence. We will not send any PATCH, DELETE, or POST requests until the procedure is confirmed.

Thank you.
