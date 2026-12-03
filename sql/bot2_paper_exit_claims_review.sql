-- Disposable review draft. Production application requires separate approval.
BEGIN;

CREATE TABLE bot2_paper.pilot_exit_claims (
    account_id text NOT NULL,
    entry_client_order_id text NOT NULL,
    action_kind text NOT NULL,
    target text NOT NULL,
    action_digest text NOT NULL CHECK (action_digest ~ '^[0-9a-f]{64}$'),
    claimed_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, entry_client_order_id, action_kind, target),
    FOREIGN KEY (account_id, entry_client_order_id)
        REFERENCES bot2_paper.order_intents (account_id, client_order_id),
    CHECK ((action_kind = 'close_position' AND target = '')
        OR (action_kind = 'cancel_protection' AND target <> ''))
);

CREATE UNIQUE INDEX bot2_cancel_claim_once
    ON bot2_paper.pilot_exit_claims (account_id, target)
    WHERE action_kind = 'cancel_protection';

ALTER TABLE bot2_paper.pilot_exit_claims ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON bot2_paper.pilot_exit_claims FROM PUBLIC, anon, authenticated, service_role;
GRANT SELECT ON bot2_paper.pilot_exit_claims TO bot2_paper_runtime;
GRANT INSERT (account_id, entry_client_order_id, action_kind, target, action_digest)
    ON bot2_paper.pilot_exit_claims TO bot2_paper_runtime;

CREATE POLICY bot2_runtime_read_exit_claims
    ON bot2_paper.pilot_exit_claims FOR SELECT TO bot2_paper_runtime USING (true);

CREATE POLICY bot2_runtime_claim_exit_once
    ON bot2_paper.pilot_exit_claims FOR INSERT TO bot2_paper_runtime
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM bot2_paper.order_intents AS intent
            JOIN bot2_paper.sessions AS session
              ON session.account_id = intent.account_id AND session.session_date = intent.session_date
            WHERE intent.account_id = pilot_exit_claims.account_id
              AND intent.client_order_id = pilot_exit_claims.entry_client_order_id
              AND intent.state = 'filled' AND intent.broker_order_id IS NOT NULL
              AND session.trading_blocked
        )
    );

COMMIT;
