-- Draft only. Revalidate market caps and update the pinned Python allowlist and
-- session date together before applying this policy to a later session.
-- December 8, 2026 snapshot: source https://stockanalysis.com/stocks/
-- BOX $6.80B, CHWY $8.17B, GTLB $9.23B, HIMS $3.47B, SHAK $3.09B.
-- PUBM $1.07B and UPST $1.69B are the small-cap additions.
ALTER POLICY bot2_supervised_pilot_reservation
ON bot2_paper.order_intents
WITH CHECK (
    session_date = (CURRENT_TIMESTAMP AT TIME ZONE 'America/New_York')::date
    AND session_date = DATE '2026-12-08'
    AND client_order_id = 'intraday-pilot-' || to_char(session_date, 'YYYY-MM-DD')
    AND strategy = 'supervised_paper_pilot'
    AND state = 'reserved'
    AND broker_order_id IS NULL
    AND symbol IN ('BOX', 'CHWY', 'GTLB', 'HIMS', 'PUBM', 'SHAK', 'UPST')
    AND reserved_risk > 0 AND reserved_risk <= 1
    AND EXISTS (
        SELECT 1 FROM bot2_paper.account_binding AS b
        WHERE b.singleton AND b.account_id = order_intents.account_id
    )
    AND EXISTS (
        SELECT 1 FROM bot2_paper.sessions AS s
        WHERE s.account_id = order_intents.account_id
          AND s.session_date = order_intents.session_date
          AND s.trading_blocked
    )
);
