-- Kernel schema, part one (architecture §5.3).

CREATE TABLE workspaces (
  workspace_id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);

CREATE TABLE artifacts (
  artifact_id TEXT PRIMARY KEY,
  mime TEXT NOT NULL, size INTEGER NOT NULL, inline BLOB, path TEXT, created_at TEXT NOT NULL);

CREATE TABLE sources (
  source_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces,
  kind TEXT NOT NULL CHECK (kind IN ('document','text','transcript','dataset','url')),
  title TEXT NOT NULL, mime TEXT NOT NULL, content_hash TEXT NOT NULL,
  original_artifact TEXT REFERENCES artifacts, markdown_artifact TEXT REFERENCES artifacts,
  parser TEXT NOT NULL, parser_version TEXT NOT NULL, parse_options_hash TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('pending','parsing','ready','failed')),
  error TEXT, meta TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
  UNIQUE (workspace_id, content_hash, parse_options_hash));

CREATE TABLE spans (
  source_id TEXT NOT NULL REFERENCES sources, span_id TEXT NOT NULL, seq INTEGER NOT NULL,
  kind TEXT NOT NULL, locator TEXT NOT NULL, text TEXT NOT NULL,
  PRIMARY KEY (source_id, span_id), UNIQUE (source_id, seq));
CREATE VIRTUAL TABLE spans_fts USING fts5(text, content='spans', content_rowid='rowid');

-- Keep the external-content FTS index in sync with spans.
CREATE TRIGGER spans_fts_ai AFTER INSERT ON spans BEGIN
  INSERT INTO spans_fts(rowid, text) VALUES (new.rowid, new.text);
END;
CREATE TRIGGER spans_fts_ad AFTER DELETE ON spans BEGIN
  INSERT INTO spans_fts(spans_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
END;
CREATE TRIGGER spans_fts_au AFTER UPDATE ON spans BEGIN
  INSERT INTO spans_fts(spans_fts, rowid, text) VALUES ('delete', old.rowid, old.text);
  INSERT INTO spans_fts(rowid, text) VALUES (new.rowid, new.text);
END;

CREATE TABLE runs (
  run_id TEXT PRIMARY KEY, workspace_id TEXT NOT NULL REFERENCES workspaces,
  app TEXT NOT NULL, spec TEXT NOT NULL, spec_hash TEXT NOT NULL,
  status TEXT NOT NULL, stop_reason TEXT, error TEXT,
  parent_run_id TEXT REFERENCES runs, ensemble_id TEXT,
  usage TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT);
CREATE INDEX runs_by_status ON runs (status);

CREATE TABLE steps (
  run_id TEXT NOT NULL REFERENCES runs, step_index INTEGER NOT NULL,
  protocol_path TEXT NOT NULL,
  as_of_seq INTEGER NOT NULL, plan TEXT NOT NULL, status TEXT NOT NULL,
  created_at TEXT NOT NULL, finished_at TEXT,
  PRIMARY KEY (run_id, step_index));

CREATE TABLE turns (
  run_id TEXT NOT NULL REFERENCES runs, turn_id TEXT NOT NULL, step_index INTEGER,
  participant_id TEXT NOT NULL, kind TEXT NOT NULL, phase TEXT NOT NULL, round INTEGER NOT NULL,
  status TEXT NOT NULL CHECK (status IN
    ('pending','running','awaiting_human','accepted','failed','cancelled','skipped')),
  attempts INTEGER NOT NULL DEFAULT 0, request_hash TEXT,
  prompt_artifact TEXT REFERENCES artifacts, transcript_artifact TEXT REFERENCES artifacts,
  output TEXT, violations TEXT, model_requested TEXT, model_served TEXT,
  usage TEXT NOT NULL DEFAULT '{}', latency_ms INTEGER, error TEXT,
  created_at TEXT NOT NULL, finished_at TEXT,
  PRIMARY KEY (run_id, turn_id));

CREATE TABLE ledger (
  run_id TEXT NOT NULL REFERENCES runs, seq INTEGER NOT NULL, event_id TEXT NOT NULL,
  turn_id TEXT, speaker TEXT NOT NULL, kind TEXT NOT NULL, criterion_id TEXT,
  targets TEXT NOT NULL DEFAULT '[]', addressed_to TEXT NOT NULL DEFAULT '[]',
  text TEXT NOT NULL DEFAULT '', value TEXT, confidence REAL,
  citations TEXT NOT NULL DEFAULT '[]', verification TEXT NOT NULL,
  tags TEXT NOT NULL DEFAULT '[]', ext TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL,
  PRIMARY KEY (run_id, seq), UNIQUE (run_id, event_id));

-- The ledger is append-only (I-3).
CREATE TRIGGER ledger_no_update BEFORE UPDATE ON ledger BEGIN
  SELECT RAISE(ABORT, 'ledger is append-only');
END;
CREATE TRIGGER ledger_no_delete BEFORE DELETE ON ledger BEGIN
  SELECT RAISE(ABORT, 'ledger is append-only');
END;

CREATE TABLE events (
  run_id TEXT NOT NULL, seq INTEGER NOT NULL, type TEXT NOT NULL, data TEXT NOT NULL,
  created_at TEXT NOT NULL, PRIMARY KEY (run_id, seq));

INSERT INTO workspaces (workspace_id, name, created_at)
VALUES ('ws_local', 'Local', strftime('%Y-%m-%dT%H:%M:%f000+00:00', 'now'));
