CREATE TABLE schedule_version (
    version_id    serial PRIMARY KEY,
    loaded_at     timestamptz NOT NULL DEFAULT now(),
    file_hash     text NOT NULL UNIQUE,
    feed_version  text,
    feed_start    date,
    feed_end      date
);
