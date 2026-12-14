-- Apply only after choosing the dedicated Bot 1 PAPER journal database and runner role.
BEGIN;
CREATE SCHEMA IF NOT EXISTS bot1_paper_exit;
REVOKE ALL ON SCHEMA bot1_paper_exit FROM PUBLIC;
CREATE TABLE IF NOT EXISTS bot1_paper_exit.intent (
    session date NOT NULL,
    symbol text NOT NULL CHECK (symbol ~ '^[A-Z][A-Z.]{0,7}$'),
    action text NOT NULL CHECK (action IN ('cancel_exits', 'close', 'restore_protection')),
    client_id text NOT NULL UNIQUE,
    quantity integer NOT NULL CHECK (quantity > 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (session, symbol, action)
);
REVOKE ALL ON bot1_paper_exit.intent FROM PUBLIC;
COMMIT;
