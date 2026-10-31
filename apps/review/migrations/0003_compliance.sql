-- Intake compliance (S3.05): the deterministic check result of a submission, as JSON.
-- NULL until every source of the submission is parsed and the checks have run.
ALTER TABLE app_review_submissions ADD COLUMN compliance TEXT;
