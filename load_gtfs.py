import csv
import hashlib
import os

import psycopg
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def blank_to_none(value):
    return None if value == "" else value


def to_int(value):
    return None if value == "" else int(value)


def to_float(value):
    return None if value == "" else float(value)


def load_routes(cur, version_id, path):
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            cur.execute(
                """
                INSERT INTO routes (
                    version_id, route_id, route_short_name, route_long_name,
                    route_type, route_color, route_text_color, route_sort_order
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    version_id,
                    row["route_id"],
                    blank_to_none(row["route_short_name"]),
                    blank_to_none(row["route_long_name"]),
                    int(row["route_type"]),
                    blank_to_none(row["route_color"]),
                    blank_to_none(row["route_text_color"]),
                    to_int(row["route_sort_order"]),
                ),
            )
            count += 1
    return count


def load_trips(cur, version_id, path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            rows.append((
                version_id,
                row["trip_id"],
                row["route_id"],
                row["service_id"],
                to_int(row["direction_id"]),
                blank_to_none(row["block_id"]),
                blank_to_none(row["shape_id"]),
                blank_to_none(row["trip_headsign"]),
            ))
    cur.executemany(
        """
        INSERT INTO trips (version_id, trip_id, route_id, service_id,
                           direction_id, block_id, shape_id, trip_headsign)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        rows,
    )
    return len(rows)


def load_stops(cur, version_id, path):
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            lat = to_float(row["stop_lat"])
            lon = to_float(row["stop_lon"])
            rows.append((
                version_id,
                row["stop_id"],
                blank_to_none(row["stop_code"]),
                blank_to_none(row["stop_name"]),
                to_int(row["location_type"]),
                blank_to_none(row["parent_station"]),
                blank_to_none(row["direction"]),
                lon,
                lat,
            ))
    cur.executemany(
        """
        INSERT INTO stops (version_id, stop_id, stop_code, stop_name,
                           location_type, parent_station, direction, geom)
        VALUES (%s, %s, %s, %s, %s, %s, %s,
                CASE WHEN %s::float8 IS NULL OR %s::float8 IS NULL THEN NULL
                     ELSE ST_SetSRID(ST_MakePoint(%s::float8, %s::float8), 4326) END)
        """,
        [r[:7] + (r[7], r[8], r[7], r[8]) for r in rows],
    )
    return len(rows)


def to_seconds(value):
    # GTFS times are "HH:MM:SS" and the hour can be 24 or more for trips
    # that run past midnight, so store them as seconds since service-day start.
    if value == "":
        return None
    h, m, s = value.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def load_stop_times(cur, version_id, path):
    count = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        with cur.copy(
            "COPY stop_times (version_id, trip_id, stop_sequence, stop_id, "
            "arrival_s, departure_s, timepoint) FROM STDIN"
        ) as copy:
            for row in reader:
                copy.write_row((
                    version_id,
                    row["trip_id"],
                    int(row["stop_sequence"]),
                    row["stop_id"],
                    to_seconds(row["arrival_time"]),
                    to_seconds(row["departure_time"]),
                    to_int(row["timepoint"]),
                ))
                count += 1
    return count


def main():
    zip_hash = file_sha256("gtfs.zip")
    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT version_id FROM schedule_version WHERE file_hash = %s",
                (zip_hash,),
            )
            existing = cur.fetchone()
            if existing:
                print(f"already loaded as version {existing[0]}, nothing to do")
                return

            cur.execute(
                "INSERT INTO schedule_version (file_hash) VALUES (%s) RETURNING version_id",
                (zip_hash,),
            )
            version_id = cur.fetchone()[0]
            n_routes = load_routes(cur, version_id, "gtfs/routes.txt")
            print(f"loaded version {version_id}: {n_routes} routes")
            n_trips = load_trips(cur, version_id, "gtfs/trips.txt")
            print(f"loaded {n_trips} trips")
            n_stops = load_stops(cur, version_id, "gtfs/stops.txt")
            print(f"loaded {n_stops} stops")
            n_times = load_stop_times(cur, version_id, "gtfs/stop_times.txt")
            print(f"loaded {n_times} stop times")


main()
