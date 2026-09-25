ALTER TABLE app_write_turns ADD COLUMN agent_target_id TEXT NOT NULL DEFAULT '';
ALTER TABLE app_write_turns ADD COLUMN agent_model_id TEXT NOT NULL DEFAULT '';
ALTER TABLE app_write_turns ADD COLUMN model_locality TEXT NOT NULL DEFAULT '';
ALTER TABLE app_write_turns ADD COLUMN expected_file_sha256 TEXT;
