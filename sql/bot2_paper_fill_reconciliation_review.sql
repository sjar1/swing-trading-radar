-- Bot 2 review draft. Apply to shared Supabase only after separate approval.
BEGIN;

ALTER POLICY bot2_runtime_pilot_update
    ON bot2_paper.order_intents
    USING ((state IN ('reserved', 'unknown') AND broker_order_id IS NULL)
        OR (state IN ('submitted', 'accepted', 'partially_filled') AND broker_order_id IS NOT NULL))
    WITH CHECK (
        (state = 'unknown' AND broker_order_id IS NULL)
        OR (state IN ('submitted', 'accepted', 'partially_filled', 'filled',
                      'canceled', 'rejected', 'expired') AND broker_order_id IS NOT NULL)
    );

CREATE OR REPLACE FUNCTION bot2_paper.validate_pilot_intent_update() RETURNS trigger
    LANGUAGE plpgsql
    SET search_path = pg_catalog
AS $pilot$
BEGIN
    IF current_user = 'bot2_paper_runtime' AND (
        NEW.version <> OLD.version + 1
        OR NOT (
            (OLD.state = 'reserved' AND NEW.state = 'unknown')
            OR (OLD.state = 'unknown' AND NEW.state IN (
                'submitted', 'accepted', 'partially_filled', 'filled',
                'canceled', 'rejected', 'expired'
            ))
            OR (OLD.state IN ('submitted', 'accepted', 'partially_filled') AND NEW.state = 'filled'
                AND OLD.broker_order_id IS NOT NULL AND NEW.broker_order_id = OLD.broker_order_id)
        )
    ) THEN
        RAISE EXCEPTION 'invalid Bot 2 pilot transition' USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$pilot$;

COMMIT;
