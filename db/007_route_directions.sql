-- TriMet's own direction names ("To Gresham", "To Portland City Center").
-- Not part of standard GTFS: TriMet ships it as route_directions.txt.
CREATE TABLE IF NOT EXISTS route_directions (
    version_id      integer NOT NULL REFERENCES schedule_version (version_id),
    route_id        text    NOT NULL,
    direction_id    integer NOT NULL,
    direction_name  text,
    PRIMARY KEY (version_id, route_id, direction_id)
);
