ALTER TABLE app_write_turns ADD COLUMN verdict TEXT CHECK (verdict IN ('kept','set_aside'));
ALTER TABLE app_write_turns ADD COLUMN verdict_at TEXT;
