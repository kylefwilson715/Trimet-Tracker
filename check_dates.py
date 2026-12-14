import os
from collections import Counter
from datetime import datetime, timezone

import psycopg
from dotenv import load_dotenv

import poller
import schedule
from servicedate import AGENCY_TZ, infer_service_date

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)


def main():
    positions = poller.fetch_feed(poller.VEHICLE_POSITIONS_URL)
    kept, n_stale, n_no_trip = poller.fresh_vehicles(positions, poller.MAX_POSITION_AGE_S)

    # Use the feed's own clock as "now", for the same reason the staleness
    # check does.
    now = datetime.fromtimestamp(positions.header.timestamp, tz=timezone.utc)
    today = now.astimezone(AGENCY_TZ).date()

    with psycopg.connect(DATABASE_URL) as conn:
        with conn.cursor() as cur:
            version_id = schedule.current_version_id(cur)
            spans = schedule.trip_spans(cur, version_id, {v["trip_id"] for v in kept})

    outcomes = Counter()
    unresolved = []
    for v in kept:
        span = spans.get(v["trip_id"])
        if span is None:
            outcomes["trip not in schedule"] += 1
            unresolved.append(v["trip_id"])
            continue
        service_date = infer_service_date(now, span[0], span[1])
        if service_date is None:
            outcomes["no date fits"] += 1
            unresolved.append(v["trip_id"])
        elif service_date == today:
            outcomes["today"] += 1
        else:
            outcomes["yesterday"] += 1

    print(f"schedule version: {version_id}")
    print(f"now (Portland):   {now.astimezone(AGENCY_TZ):%Y-%m-%d %H:%M:%S}")
    print(f"fresh vehicles:   {len(kept)}")
    for name in ("today", "yesterday", "no date fits", "trip not in schedule"):
        print(f"  {name:<22}{outcomes[name]}")
    if unresolved:
        print("first few unresolved trip ids:", unresolved[:5])


if __name__ == "__main__":
    main()
