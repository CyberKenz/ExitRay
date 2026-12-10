-- Durable share links: store the completed scan result in the share row so a
-- shared report survives an API restart (scan_state is still in-memory).
-- Existing rows created before this migration have result NULL and are treated
-- as unavailable by GET /v1/share/{scan_id}.
ALTER TABLE share_links ADD COLUMN IF NOT EXISTS result JSONB;
