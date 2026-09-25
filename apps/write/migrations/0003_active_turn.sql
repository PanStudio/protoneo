CREATE UNIQUE INDEX app_write_one_active_turn
ON app_write_turns(session_id) WHERE status IN ('pending','running');
