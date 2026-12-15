-- The poller now finds each trip in the newest schedule version that has it,
-- looking trips up by trip_id alone. The primary key starts with version_id,
-- so it can't serve that lookup; this index can.
CREATE INDEX IF NOT EXISTS stop_times_trip_idx ON stop_times (trip_id, version_id);

-- Trips the poller saw but couldn't find in any loaded schedule. A jump here
-- means the schedule is stale or a load failed.
ALTER TABLE poll_log ADD COLUMN IF NOT EXISTS not_in_schedule integer;
