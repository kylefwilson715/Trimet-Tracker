-- When each trip was last seen, on TriMet's clock (the feed header time).
-- Used to detect gaps; updated_at stays as the database's own write time.
ALTER TABLE trip_progress ADD COLUMN IF NOT EXISTS seen_at timestamptz;
