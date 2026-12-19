-- lead_runs: one row per firm per day, used as a D1-level dedup lock
-- for runLeadsForFirm.  INSERT OR IGNORE means only the first caller
-- proceeds; subsequent callers see changes=0 and skip the search.
CREATE TABLE IF NOT EXISTS lead_runs (
  firm_code TEXT NOT NULL,
  day       TEXT NOT NULL,
  started_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (firm_code, day)
);
