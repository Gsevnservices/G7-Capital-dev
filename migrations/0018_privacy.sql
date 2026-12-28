-- 0018_privacy.sql — consent records, account closing and the customer's own "my details" link

-- What each person agreed to, word for word, and when
CREATE TABLE IF NOT EXISTS consents (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  firm_code   TEXT NOT NULL,
  who         TEXT NOT NULL,                -- 'owner' or 'customer'
  customer_id TEXT NOT NULL DEFAULT '',     -- customers.id when who = 'customer'
  notice      TEXT NOT NULL,                -- version, e.g. signup-v1
  lang        TEXT NOT NULL DEFAULT 'en',
  wording     TEXT NOT NULL,
  at          TEXT NOT NULL                 -- ISO datetime
);
CREATE INDEX IF NOT EXISTS idx_consents_firm ON consents (firm_code, customer_id);

-- Closed accounts: locked at closed_at, erased by the nightly job after erase_after
CREATE TABLE IF NOT EXISTS closures (
  firm_code   TEXT PRIMARY KEY,
  closed_at   TEXT NOT NULL,
  erase_after TEXT NOT NULL,
  reason      TEXT NOT NULL DEFAULT 'delete',   -- 'delete' or 'withdraw'
  erased_at   TEXT,
  tax_name    TEXT NOT NULL DEFAULT ''          -- business name, kept with payment records only if they ever paid
);

-- Private "see or change my details" links given to end customers. Only a scrambled copy is kept.
CREATE TABLE IF NOT EXISTS customer_links (
  token_hash  TEXT PRIMARY KEY,
  firm_code   TEXT NOT NULL,
  customer_id TEXT NOT NULL,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_customer_links_customer ON customer_links (firm_code, customer_id);

-- Older payment events were stored whole, with the payer's email, phone and card details
UPDATE billing_events SET payload_json = '{}' WHERE payload_json LIKE '%"entity"%';
