-- ProtoNeo Review app tables (architecture §23.1). Built-in programs are not stored:
-- they load from apps/review/programs/builtins so an upgrade changes them without a data
-- migration. This table holds custom programs as validated canonical JSON.
CREATE TABLE app_review_programs (
  program_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  kind TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL);

CREATE TABLE app_review_submissions (
  submission_id TEXT PRIMARY KEY,
  program_id TEXT NOT NULL,
  title TEXT NOT NULL,
  source_ids TEXT NOT NULL,
  created_at TEXT NOT NULL);

-- run_id points at the kernel runs table; the app never joins it (rule 4).
CREATE TABLE app_review_jobs (
  job_id TEXT PRIMARY KEY,
  submission_id TEXT NOT NULL REFERENCES app_review_submissions,
  program_id TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('author','advisor','reviewer','organizer','instructor')),
  run_id TEXT NOT NULL UNIQUE,
  policy_ack TEXT,
  created_at TEXT NOT NULL);

CREATE INDEX app_review_jobs_created ON app_review_jobs (created_at);
