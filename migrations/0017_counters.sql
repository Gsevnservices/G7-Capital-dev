-- 0017_counters.sql — exact counters for rate limits and daily spending limits
-- KV counters can be beaten by sending many requests at once. D1 adds up exactly.
CREATE TABLE IF NOT EXISTS counters (
  key        TEXT PRIMARY KEY,     -- e.g. login:firm:ABC123
  n          REAL NOT NULL DEFAULT 0,
  expires_at INTEGER NOT NULL      -- unix seconds; after this the count restarts
);
CREATE INDEX IF NOT EXISTS idx_counters_expires ON counters (expires_at);
