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


main()
