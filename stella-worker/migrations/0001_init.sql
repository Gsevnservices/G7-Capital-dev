-- Stella platform v1. All times are milliseconds since 1970 (UTC). Prices are whole rupees.

-- One shop per G7 account. owner_user_id is the G7 firm code.
CREATE TABLE shops (
  id TEXT PRIMARY KEY,
  owner_user_id TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  area TEXT NOT NULL,
  city TEXT NOT NULL,
  address TEXT NOT NULL,
  phone TEXT NOT NULL,
  whatsapp TEXT NOT NULL,
  email TEXT NOT NULL DEFAULT '',          -- optional: where "Your content is ready" goes
  language TEXT NOT NULL,
  handle TEXT NOT NULL DEFAULT '',
  accent TEXT NOT NULL,
  accent2 TEXT NOT NULL,
  logo_key TEXT,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);

CREATE TABLE photos (
  id TEXT PRIMARY KEY,
  shop_id TEXT NOT NULL REFERENCES shops(id),
  r2_key TEXT NOT NULL,
  original_name TEXT NOT NULL,
  product_name TEXT NOT NULL,
  price INTEGER NOT NULL,
  mrp INTEGER,
  offer TEXT NOT NULL DEFAULT '',
  width INTEGER NOT NULL,
  height INTEGER NOT NULL,
  bytes INTEGER NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX photos_shop ON photos(shop_id, created_at);

-- locked_by holds a one-time lock, so a slow computer cannot finish a job that was given to another.
CREATE TABLE jobs (
  id TEXT PRIMARY KEY,
  shop_id TEXT NOT NULL REFERENCES shops(id),
  photo_id TEXT NOT NULL REFERENCES photos(id),
  kind TEXT NOT NULL DEFAULT 'cinematic' CHECK (kind IN ('cinematic')),
  status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','rendering','done','failed')),
  attempts INTEGER NOT NULL DEFAULT 0,
  locked_by TEXT,
  locked_at INTEGER,
  error TEXT,
  created_at INTEGER NOT NULL,
  updated_at INTEGER NOT NULL
);
CREATE INDEX jobs_queue ON jobs(status, created_at);
CREATE INDEX jobs_shop ON jobs(shop_id, created_at);
CREATE INDEX jobs_photo ON jobs(photo_id);

CREATE TABLE outputs (
  id TEXT PRIMARY KEY,
  job_id TEXT NOT NULL REFERENCES jobs(id),
  shop_id TEXT NOT NULL REFERENCES shops(id),
  kind TEXT NOT NULL CHECK (kind IN ('reel','post_4x5','status_9x16','caption','verify')),
  r2_key TEXT NOT NULL,
  bytes INTEGER NOT NULL,
  created_at INTEGER NOT NULL,
  UNIQUE (job_id, kind)
);

-- Audit trail. Never holds names, phone numbers or email addresses.
CREATE TABLE events (
  id TEXT PRIMARY KEY,
  shop_id TEXT,
  type TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  created_at INTEGER NOT NULL
);
CREATE INDEX events_shop ON events(shop_id, type, created_at);
