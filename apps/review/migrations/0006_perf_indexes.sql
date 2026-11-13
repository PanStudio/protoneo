-- Composite indexes for program queues and job listings.
CREATE INDEX IF NOT EXISTS app_review_jobs_program_created
  ON app_review_jobs (program_id, created_at, job_id);
CREATE INDEX IF NOT EXISTS app_review_jobs_submission_created
  ON app_review_jobs (submission_id, created_at);
CREATE INDEX IF NOT EXISTS app_review_submissions_program_created
  ON app_review_submissions (program_id, created_at);
