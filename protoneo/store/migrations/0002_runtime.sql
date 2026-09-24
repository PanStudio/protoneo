-- Kernel schema, part two (architecture §5.3): reports, ensembles, jobs and the LLM cache.

CREATE TABLE reports (
  report_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs, template_id TEXT NOT NULL,
  revision INTEGER NOT NULL, status TEXT NOT NULL, body TEXT NOT NULL,
  structured TEXT NOT NULL, protected_fields TEXT NOT NULL DEFAULT '[]',
  edited_by TEXT, created_at TEXT NOT NULL, UNIQUE (run_id, template_id, revision));

CREATE TABLE ensembles (
  ensemble_id TEXT PRIMARY KEY, spec TEXT NOT NULL, status TEXT NOT NULL,
  result TEXT, created_at TEXT NOT NULL, finished_at TEXT);

CREATE TABLE jobs (
  job_id TEXT PRIMARY KEY, kind TEXT NOT NULL, ref_id TEXT NOT NULL,
  status TEXT NOT NULL CHECK (status IN ('queued','leased','done','failed','cancelled')),
  lease_owner TEXT, lease_until TEXT, attempts INTEGER NOT NULL DEFAULT 0,
  error TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
CREATE INDEX jobs_by_status ON jobs (status, created_at);

CREATE TABLE llm_cache (
  cache_key TEXT PRIMARY KEY, model TEXT NOT NULL, request TEXT NOT NULL,
  response TEXT NOT NULL, created_at TEXT NOT NULL);
