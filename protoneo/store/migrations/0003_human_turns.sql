-- Human turns (S2.07, architecture §8.5): how a step waits for its human participants.
-- human_wait is the protocol's choice for the step; human_deadline is when a skip_after
-- step stops waiting and skips the human turns still open.
ALTER TABLE steps ADD COLUMN human_wait TEXT NOT NULL DEFAULT 'block';
ALTER TABLE steps ADD COLUMN human_deadline TEXT;
