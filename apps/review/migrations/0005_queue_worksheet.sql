-- The program queue (D-36) and the reviewer's venue form (D-37).
CREATE TABLE app_review_packets (
  submission_id TEXT PRIMARY KEY,
  program_id TEXT NOT NULL,
  packet_key TEXT NOT NULL,
  track TEXT,
  form_text TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (program_id, packet_key)
);
CREATE TABLE app_review_worksheets (
  job_id TEXT PRIMARY KEY,
  status TEXT NOT NULL CHECK (status IN ('draft', 'ready', 'exported')),
  fields TEXT NOT NULL,
  exported_at TEXT,
  updated_at TEXT NOT NULL
);
