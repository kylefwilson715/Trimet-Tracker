-- One row per trip currently running: how far along it was at the last poll.
CREATE TABLE trip_progress (
    service_date        date    NOT NULL,
    trip_id             text    NOT NULL,
    last_stop_sequence  integer NOT NULL,
    vehicle_id          text,
    updated_at          timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (service_date, trip_id)
);

-- One row per trip per stop passed, frozen at the moment the bus moved on.
CREATE TABLE stop_arrival (
    service_date   date    NOT NULL,
    trip_id        text    NOT NULL,
    stop_sequence  integer NOT NULL,
    delay_s        integer NOT NULL,
    version_id     integer NOT NULL REFERENCES schedule_version (version_id),
    vehicle_id     text,
    recorded_at    timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (service_date, trip_id, stop_sequence)
);
