import os
from collections import Counter
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv

import freeze
import poller
import schedule
import store
from servicedate import infer_service_date

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)
MAX_PROGRESS_AGE_S = int(os.environ.get("MAX_PROGRESS_AGE_S", "120"))


def run_cycle(conn):
    """Fetch both feeds once and record whatever stops buses have passed."""
    positions = poller.fetch_feed(poller.VEHICLE_POSITIONS_URL)
    updates = poller.fetch_feed(poller.TRIP_UPDATES_URL)
    kept, n_stale, n_no_trip = poller.fresh_vehicles(positions, poller.MAX_POSITION_AGE_S)

    # The feed's own clock, for the same reason the staleness check uses it.
    now = datetime.fromtimestamp(positions.header.timestamp, tz=timezone.utc)

    stats = Counter(stale=n_stale, no_trip=n_no_trip)
    with conn.cursor() as cur:
        version_id = schedule.current_version_id(cur)
        spans = schedule.trip_spans(cur, version_id, {v["trip_id"] for v in kept})

        vehicles = []
        for v in kept:
            span = spans.get(v["trip_id"])
            if span is None:
                stats["not_in_schedule"] += 1
                continue
            service_date = infer_service_date(now, span[0], span[1])
            if service_date is None:
                stats["no_date_fits"] += 1
                continue
            vehicles.append({**v, "service_date": service_date})

        progress = store.load_progress(cur, vehicles, now)
        seqs = store.schedule_sequences(cur, version_id, {v["trip_id"] for v in vehicles})
        delays = freeze.delays_by_trip(updates)

        arrivals, progress_writes, counts = freeze.plan_updates(
            vehicles, progress, delays, seqs, MAX_PROGRESS_AGE_S
        )
        store.write_updates(cur, version_id, arrivals, progress_writes, now)
    conn.commit()

    stats.update(counts)
    stats["vehicles_used"] = len(vehicles) - counts["duplicate_vehicle"]
    return stats


def main():
    with psycopg.connect(DATABASE_URL) as conn:
        stats = run_cycle(conn)
    for name in (
        "vehicles_used", "new_trip", "resumed_after_gap", "not_moved", "advanced",
        "stops_frozen", "no_delay_data", "duplicate_vehicle", "stale", "no_trip",
        "not_in_schedule", "no_date_fits",
    ):
        print(f"{name:<18}{stats[name]}")


if __name__ == "__main__":
    main()
