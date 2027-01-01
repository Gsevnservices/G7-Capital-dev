-- Progress shown on My content, and whether the computer that makes the content is there.

-- What the Mac is doing right now. Only means something while status = 'rendering'.
ALTER TABLE jobs ADD COLUMN step TEXT CHECK (step IN ('cutout','scene','reel','checking'));

-- One row only: when the Mac last asked for work or sent something.
CREATE TABLE heartbeat (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  seen_at INTEGER NOT NULL
);
INSERT INTO heartbeat (id, seen_at) VALUES (1, 0);
