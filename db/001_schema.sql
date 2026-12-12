CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE schedule_version (
    version_id    serial PRIMARY KEY,
    loaded_at     timestamptz NOT NULL DEFAULT now(),
    file_hash     text NOT NULL UNIQUE,
    feed_version  text,
    feed_start    date,
    feed_end      date
);

CREATE TABLE routes (
    version_id        integer NOT NULL REFERENCES schedule_version (version_id),
    route_id          text    NOT NULL,
    route_short_name  text,
    route_long_name   text,
    route_type        integer NOT NULL,
    route_color       text,
    route_text_color  text,
    route_sort_order  integer,
    PRIMARY KEY (version_id, route_id)
);

CREATE TABLE trips (
    version_id     integer NOT NULL,
    trip_id        text    NOT NULL,
    route_id       text    NOT NULL,
    service_id     text    NOT NULL,
    direction_id   integer,
    block_id       text,
    shape_id       text,
    trip_headsign  text,
    PRIMARY KEY (version_id, trip_id),
    FOREIGN KEY (version_id, route_id) REFERENCES routes (version_id, route_id)
);

CREATE TABLE stops (
    version_id     integer NOT NULL REFERENCES schedule_version (version_id),
    stop_id        text    NOT NULL,
    stop_code      text,
    stop_name      text,
    location_type  integer,
    parent_station text,
    direction      text,
    geom           geometry(Point, 4326),
    PRIMARY KEY (version_id, stop_id)
);
CREATE INDEX stops_geom_idx ON stops USING gist (geom);

CREATE TABLE stop_times (
    version_id     integer NOT NULL,
    trip_id        text    NOT NULL,
    stop_sequence  integer NOT NULL,
    stop_id        text    NOT NULL,
    arrival_s      integer,
    departure_s    integer,
    timepoint      integer,
    PRIMARY KEY (version_id, trip_id, stop_sequence),
    FOREIGN KEY (version_id, trip_id) REFERENCES trips (version_id, trip_id)
);
