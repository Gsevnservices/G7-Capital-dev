-- Add opus column to cost_daily so Opus spend is tracked separately from Sonnet.
ALTER TABLE cost_daily ADD COLUMN opus REAL NOT NULL DEFAULT 0;
