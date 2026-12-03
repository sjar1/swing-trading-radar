-- Review draft for Bot 2 only. Apply after separate approval.
-- The runtime can record an attempt and its observed broker acknowledgment.
BEGIN;

GRANT UPDATE (state, broker_order_id, version, updated_at)
    ON bot2_paper.order_intents TO bot2_paper_runtime;
GRANT INSERT (account_id, client_order_id, broker_order_id, broker_status, event_at)
    ON bot2_paper.order_events TO bot2_paper_runtime;

CREATE POLICY bot2_runtime_pilot_update
    ON bot2_paper.order_intents FOR UPDATE TO bot2_paper_runtime
    USING (state IN ('reserved', 'unknown') AND broker_order_id IS NULL)
    WITH CHECK (
        (state = 'unknown' AND broker_order_id IS NULL)
        OR (state IN ('submitted', 'accepted', 'partially_filled', 'filled',
                      'canceled', 'rejected', 'expired') AND broker_order_id IS NOT NULL)
    );

CREATE FUNCTION bot2_paper.validate_pilot_intent_update() RETURNS trigger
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
        )
    ) THEN
        RAISE EXCEPTION 'invalid Bot 2 pilot transition' USING ERRCODE = '42501';
    END IF;
    RETURN NEW;
END;
$pilot$;

REVOKE ALL ON FUNCTION bot2_paper.validate_pilot_intent_update() FROM PUBLIC;
CREATE TRIGGER bot2_validate_pilot_intent_update
    BEFORE UPDATE ON bot2_paper.order_intents
    FOR EACH ROW EXECUTE FUNCTION bot2_paper.validate_pilot_intent_update();

CREATE POLICY bot2_runtime_pilot_append
    ON bot2_paper.order_events FOR INSERT TO bot2_paper_runtime
    WITH CHECK (
        broker_order_id IS NOT NULL
        AND EXISTS (
            SELECT 1
            FROM bot2_paper.order_intents AS intent
            WHERE intent.account_id = order_events.account_id
                AND intent.client_order_id = order_events.client_order_id
                AND intent.broker_order_id = order_events.broker_order_id
                AND (intent.state = order_events.broker_status
                     OR (intent.state = 'accepted' AND order_events.broker_status = 'new')
                     OR (intent.state = 'submitted' AND order_events.broker_status = 'pending_new'))
        )
    );

COMMIT;
