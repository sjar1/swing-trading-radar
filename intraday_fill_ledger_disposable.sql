-- DISPOSABLE TEST ONLY. NOT AUTHORIZED FOR PRODUCTION.
CREATE SCHEMA IF NOT EXISTS intraday_paper;
CREATE TABLE IF NOT EXISTS intraday_paper.broker_fills_disposable (
  account_id text NOT NULL CHECK(length(trim(account_id))>0),
  fill_id text NOT NULL CHECK(length(trim(fill_id))>0),
  order_id text NOT NULL CHECK(length(trim(order_id))>0),
  symbol text NOT NULL CHECK(length(trim(symbol))>0),
  side text NOT NULL CHECK(side IN ('buy','sell')),
  quantity numeric(24,8) NOT NULL CHECK(quantity>0),
  price numeric(24,8) NOT NULL CHECK(price>0),
  filled_at timestamptz NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(account_id,fill_id)
);
CREATE INDEX IF NOT EXISTS broker_fills_disposable_order_idx
  ON intraday_paper.broker_fills_disposable(account_id,order_id);
