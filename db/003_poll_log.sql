-- One row per poll attempt: the collector's own health record. Gaps in
-- stop_arrival can be explained by checking whether the poller was running.
CREATE TABLE poll_log (
    poll_id        bigserial PRIMARY KEY,
    polled_at      timestamptz NOT NULL DEFAULT now(),
    ok             boolean NOT NULL,
    duration_ms    integer,
    vehicles_used  integer,
    stops_frozen   integer,
    error          text
);
CREATE INDEX poll_log_time_idx ON poll_log (polled_at);
