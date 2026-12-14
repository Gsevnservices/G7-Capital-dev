-- ═══════════════════════════════════════════════════════════════
-- G7 Scout — Move high-frequency KV writes to D1
-- Migration 0012: cron_reports, email_log, cost_daily
--
-- Saves ~11 KV writes per firm per day:
--   cost tracking:  6 writes → 0 (3 keys × 2 flushes)
--   cron reports:   2 writes → 0 (prep + send phases)
--   email dedupe:   3 writes → 0 (morning + news + weekly)
-- ═══════════════════════════════════════════════════════════════

-- Per-firm per-day cron report (replaces KV cron:report:{day}:{firm})
CREATE TABLE IF NOT EXISTS cron_reports (
  firm_code  TEXT NOT NULL,
  day        TEXT NOT NULL,
  phase      TEXT NOT NULL DEFAULT '',          -- 'prep' or 'send'
  payload    TEXT NOT NULL DEFAULT '{}',        -- JSON: step timings, statuses
  created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (firm_code, day)
);

CREATE INDEX IF NOT EXISTS idx_cron_reports_day
  ON cron_reports (day);

-- Email send log / dedupe (replaces KV email:morning:{firm}:{day}, market:emailed:{firm}:{day}, email:weekly:{firm}:{week})
CREATE TABLE IF NOT EXISTS email_log (
  firm_code  TEXT NOT NULL,
  day        TEXT NOT NULL,                     -- ISO date or ISO week for weekly
  kind       TEXT NOT NULL,                     -- 'morning', 'news', 'weekly', 'freenudge'
  resend_id  TEXT NOT NULL DEFAULT '',
  sent_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (firm_code, day, kind)
);

CREATE INDEX IF NOT EXISTS idx_email_log_day
  ON email_log (day, kind);

-- Per-firm per-day cost tracking (replaces KV cost:{day}:{firm}, cost:{day}:{firm}:src)
CREATE TABLE IF NOT EXISTS cost_daily (
  firm_code  TEXT NOT NULL,                     -- firm code or 'SHARED' or 'total'
  day        TEXT NOT NULL,
  usd        REAL NOT NULL DEFAULT 0,
  haiku      REAL NOT NULL DEFAULT 0,
  sonnet     REAL NOT NULL DEFAULT 0,
  places_text    REAL NOT NULL DEFAULT 0,
  places_details REAL NOT NULL DEFAULT 0,
  updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  PRIMARY KEY (firm_code, day)
);
