-- Batches (S3.10): one program over many inputs. An item is one input file; its job and
-- run are filled in once launched. The cohort view reads runs through the kernel API.
CREATE TABLE app_review_batches (
  batch_id TEXT PRIMARY KEY,
  program_id TEXT NOT NULL,
  label TEXT NOT NULL,
  role TEXT NOT NULL,
  seed INTEGER NOT NULL,
  policy_ack TEXT,
  created_at TEXT NOT NULL);

CREATE TABLE app_review_batch_items (
  batch_id TEXT NOT NULL REFERENCES app_review_batches,
  item_key TEXT NOT NULL,
  input_path TEXT NOT NULL,
  job_id TEXT,
  run_id TEXT,
  status TEXT NOT NULL CHECK (status IN ('pending','running','completed','failed','stopped')),
  error TEXT,
  PRIMARY KEY (batch_id, item_key));
