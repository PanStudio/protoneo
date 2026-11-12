-- Reading room tables (D-40): notes on sources and conversations with a reader.
-- Their own scope, kernel.reading, keeps the kernel scope's version line free:
-- a server that predates these tables ignores the scope and still opens the file.

CREATE TABLE notes (
  note_id TEXT PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES sources ON DELETE CASCADE,
  anchor TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX notes_by_source ON notes (source_id, created_at, note_id);

CREATE TABLE conversations (
  conversation_id TEXT PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES sources ON DELETE CASCADE,
  run_id TEXT REFERENCES runs ON DELETE SET NULL,
  title TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX conversations_by_source ON conversations (source_id, updated_at, conversation_id);

CREATE TABLE conversation_exchanges (
  exchange_id TEXT PRIMARY KEY,
  conversation_id TEXT NOT NULL REFERENCES conversations ON DELETE CASCADE,
  seq INTEGER NOT NULL,
  question TEXT NOT NULL,
  anchor TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('answering','complete','failed','interrupted')),
  answer TEXT,
  error TEXT,
  model TEXT,
  latency_ms INTEGER,
  prompt_tokens INTEGER,
  completion_tokens INTEGER,
  created_at TEXT NOT NULL,
  completed_at TEXT,
  UNIQUE (conversation_id, seq)
);
