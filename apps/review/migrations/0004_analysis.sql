-- The claims map and graph of a source (D-27, D-30), one row per source and reused by every
-- run. ``body`` is the whole analysis as JSON; status is a column so a restart can find the
-- rows it must resume.
CREATE TABLE app_review_analysis (
  source_id TEXT PRIMARY KEY,
  status TEXT NOT NULL CHECK (status IN ('waiting','running','done','failed')),
  body TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL);

CREATE INDEX app_review_analysis_status ON app_review_analysis (status);
