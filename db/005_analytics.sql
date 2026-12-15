-- Every recorded arrival with its schedule context. The analysis reads this
-- view, not the raw table, so the joins live in one place.
CREATE VIEW arrival_detail AS
SELECT a.service_date,
       a.trip_id,
       a.stop_sequence,
       a.delay_s,
       a.vehicle_id,
       st.stop_id,
       st.timepoint = 1                              AS is_timepoint,
       (COALESCE(st.departure_s, st.arrival_s) / 3600) % 24 AS sched_hour,
       t.route_id,
       t.direction_id,
       COALESCE(r.route_short_name, r.route_long_name) AS route_name,
       r.route_type
FROM stop_arrival a
JOIN stop_times st ON st.version_id = a.version_id
                  AND st.trip_id = a.trip_id
                  AND st.stop_sequence = a.stop_sequence
JOIN trips t  ON t.version_id = a.version_id AND t.trip_id = a.trip_id
JOIN routes r ON r.version_id = t.version_id AND r.route_id = t.route_id;
