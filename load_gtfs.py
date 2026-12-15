import csv
import hashlib
import io
import logging
import os
import sys
import tempfile
import zipfile

import psycopg
import requests
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)
GTFS_URL = os.environ.get("GTFS_URL", "https://developer.trimet.org/schedule/gtfs.zip")

log = logging.getLogger("loader")


def blank_to_none(value):
    return None if value == "" else value


def to_int(value):
    return None if value == "" else int(value)


def to_float(value):
    return None if value == "" else float(value)


def to_seconds(value):
    # GTFS times are "HH:MM:SS" and the hour can be 24 or more for trips
    # that run past midnight, so store them as seconds since service-day start.
    if value == "":
        return None
    h, m, s = value.strip().split(":")
    return int(h) * 3600 + int(m) * 60 + int(s)


def to_date(value):
    # GTFS dates are YYYYMMDD
    return None if value == "" else f"{value[:4]}-{value[4:6]}-{value[6:]}"


def rows(zf, name):
    """CSV rows of one file inside the zip, read straight from the archive.

    Nothing is extracted to disk, so a file name inside the zip can never
    write anywhere it shouldn't.
    """
    with zf.open(name) as raw:
        yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig", newline=""))


def load_routes(cur, version_id, zf):
    data = [
        (
            version_id,
            r["route_id"],
            blank_to_none(r["route_short_name"]),
            blank_to_none(r["route_long_name"]),
            int(r["route_type"]),
            blank_to_none(r.get("route_color", "")),
            blank_to_none(r.get("route_text_color", "")),
            to_int(r.get("route_sort_order", "")),
        )
        for r in rows(zf, "routes.txt")
    ]
    cur.executemany(
        """
        INSERT INTO routes (version_id, route_id, route_short_name, route_long_name,
                            route_type, route_color, route_text_color, route_sort_order)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        data,
    )
    return len(data)


def load_trips(cur, version_id, zf):
    data = [
        (
            version_id,
            r["trip_id"],
            r["route_id"],
            r["service_id"],
            to_int(r.get("direction_id", "")),
            blank_to_none(r.get("block_id", "")),
            blank_to_none(r.get("shape_id", "")),
            blank_to_none(r.get("trip_headsign", "")),
        )
        for r in rows(zf, "trips.txt")
    ]
    cur.executemany(
        """
        INSERT INTO trips (version_id, trip_id, route_id, service_id,
                           direction_id, block_id, shape_id, trip_headsign)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """,
        data,
    )
    return len(data)


def load_stops(cur, version_id, zf):
    data = []
    for r in rows(zf, "stops.txt"):
        lon, lat = to_float(r["stop_lon"]), to_float(r["stop_lat"])
        data.append((
            version_id,
            r["stop_id"],
            blank_to_none(r.get("stop_code", "")),
            blank_to_none(r.get("stop_name", "")),
            to_int(r.get("location_type", "")),
            blank_to_none(r.get("parent_station", "")),
            blank_to_none(r.get("direction", "")),
            lon, lat, lon, lat,
        ))
    cur.executemany(
        """
        INSERT INTO stops (version_id, stop_id, stop_code, stop_name,
                           location_type, parent_station, direction, geom)
        VALUES (%s, %s, %s, %s, %s, %s, %s,
                CASE WHEN %s::float8 IS NULL OR %s::float8 IS NULL THEN NULL
                     ELSE ST_SetSRID(ST_MakePoint(%s::float8, %s::float8), 4326) END)
        """,
        data,
    )
    return len(data)


def load_stop_times(cur, version_id, zf):
    count = 0
    with cur.copy(
        "COPY stop_times (version_id, trip_id, stop_sequence, stop_id, "
        "arrival_s, departure_s, timepoint) FROM STDIN"
    ) as copy:
        for r in rows(zf, "stop_times.txt"):
            copy.write_row((
                version_id,
                r["trip_id"],
                int(r["stop_sequence"]),
                r["stop_id"],
                to_seconds(r["arrival_time"]),
                to_seconds(r["departure_time"]),
                to_int(r.get("timepoint", "")),
            ))
            count += 1
    return count


def load_route_directions(cur, version_id, zf):
    """TriMet's direction names. Optional: skipped if the zip doesn't have them."""
    if "route_directions.txt" not in zf.namelist():
        return 0
    data = [
        (version_id, r["route_id"], int(r["direction_id"]), blank_to_none(r.get("direction_name", "")))
        for r in rows(zf, "route_directions.txt")
    ]
    cur.executemany(
        """
        INSERT INTO route_directions (version_id, route_id, direction_id, direction_name)
        VALUES (%s, %s, %s, %s)
        """,
        data,
    )
    return len(data)


def record_feed_info(cur, version_id, zf):
    """Copy the feed's own version label and date range, if it has them."""
    if "feed_info.txt" not in zf.namelist():
        return
    info = next(rows(zf, "feed_info.txt"), None)
    if info is None:
        return
    cur.execute(
        """
        UPDATE schedule_version
        SET feed_version = %s, feed_start = %s, feed_end = %s
        WHERE version_id = %s
        """,
        (
            blank_to_none(info.get("feed_version", "")),
            to_date(info.get("feed_start_date", "")),
            to_date(info.get("feed_end_date", "")),
            version_id,
        ),
    )


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_zip(conn, zip_path):
    """Load one GTFS zip as a new schedule version, unless it's already loaded.

    Returns the new version_id, or None if this exact file was loaded before.
    Everything happens in one transaction: a failure part way through leaves
    no half-loaded version behind.
    """
    zip_hash = file_sha256(zip_path)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("SELECT version_id FROM schedule_version WHERE file_hash = %s", (zip_hash,))
            existing = cur.fetchone()
            if existing:
                log.info("schedule unchanged (already loaded as version %d)", existing[0])
                return None

            cur.execute(
                "INSERT INTO schedule_version (file_hash) VALUES (%s) RETURNING version_id",
                (zip_hash,),
            )
            version_id = cur.fetchone()[0]
            with zipfile.ZipFile(zip_path) as zf:
                record_feed_info(cur, version_id, zf)
                n_routes = load_routes(cur, version_id, zf)
                n_trips = load_trips(cur, version_id, zf)
                n_stops = load_stops(cur, version_id, zf)
                n_times = load_stop_times(cur, version_id, zf)
                load_route_directions(cur, version_id, zf)
    log.info(
        "loaded version %d: %d routes, %d trips, %d stops, %d stop times",
        version_id, n_routes, n_trips, n_stops, n_times,
    )
    return version_id


def download(url, dest):
    with requests.get(url, stream=True, timeout=120) as resp:
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(1024 * 1024):
                f.write(chunk)


def run_once(conn, url=GTFS_URL):
    """Download the current schedule and load it if it's new."""
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = os.path.join(tmp, "gtfs.zip")
        download(url, zip_path)
        return load_zip(conn, zip_path)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    with psycopg.connect(DATABASE_URL) as conn:
        # Optional: load a local zip instead of downloading, e.g. for testing.
        if len(sys.argv) > 1:
            load_zip(conn, sys.argv[1])
        else:
            run_once(conn)


if __name__ == "__main__":
    main()
