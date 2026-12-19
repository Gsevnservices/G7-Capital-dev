-- search_log: tracks every Places search to avoid repeating empty searches.
-- A route+area+query combination that returned 0 new places is never retried.
CREATE TABLE IF NOT EXISTS search_log (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  firm_code  TEXT    NOT NULL,
  route_id   TEXT    NOT NULL,
  query      TEXT    NOT NULL,
  area       TEXT    NOT NULL,
  page       INTEGER NOT NULL DEFAULT 0,
  day        TEXT    NOT NULL,
  new_count  INTEGER NOT NULL DEFAULT 0,
  total_count INTEGER NOT NULL DEFAULT 0,
  created_at TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);
CREATE INDEX IF NOT EXISTS idx_search_log_lookup ON search_log (firm_code, route_id, area, new_count);
CREATE INDEX IF NOT EXISTS idx_search_log_day    ON search_log (firm_code, day);
