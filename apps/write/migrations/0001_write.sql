CREATE TABLE app_write_sessions (
  session_id TEXT PRIMARY KEY,
  workspace_path TEXT NOT NULL,
  active_file TEXT NOT NULL,
  origin_review_run_id TEXT,
  agent_session_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX app_write_sessions_created ON app_write_sessions(created_at);

CREATE TABLE app_write_turns (
  turn_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL REFERENCES app_write_sessions(session_id),
  task_prompt TEXT NOT NULL,
  weakness_ids TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending','running','completed','failed','cancelled')),
  agent_session_id TEXT,
  exit_code INTEGER,
  outcome TEXT,
  diff_text TEXT NOT NULL DEFAULT '',
  error TEXT,
  created_at TEXT NOT NULL,
  completed_at TEXT
);
CREATE INDEX app_write_turns_session ON app_write_turns(session_id, created_at);

CREATE TABLE app_write_events (
  event_id INTEGER PRIMARY KEY AUTOINCREMENT,
  turn_id TEXT NOT NULL REFERENCES app_write_turns(turn_id),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL
);
CREATE INDEX app_write_events_turn ON app_write_events(turn_id, event_id);

CREATE TABLE app_write_verifications (
  verification_id TEXT PRIMARY KEY,
  session_id TEXT NOT NULL REFERENCES app_write_sessions(session_id),
  turn_id TEXT NOT NULL REFERENCES app_write_turns(turn_id),
  source_id TEXT NOT NULL,
  review_job_id TEXT NOT NULL,
  review_run_id TEXT NOT NULL,
  created_at TEXT NOT NULL
);
