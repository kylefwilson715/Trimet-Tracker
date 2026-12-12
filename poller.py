import os

import requests
from dotenv import load_dotenv
from google.transit import gtfs_realtime_pb2

load_dotenv()

APP_ID = os.environ.get("TRIMET_APP_ID", "")
MAX_POSITION_AGE_S = int(os.environ.get("MAX_POSITION_AGE_S", "90"))
HTTP_TIMEOUT_S = 20

TRIP_UPDATES_URL = "https://developer.trimet.org/ws/V1/TripUpdate"
VEHICLE_POSITIONS_URL = "https://developer.trimet.org/ws/V1/VehiclePositions"


def fetch_feed(url):
    response = requests.get(url, params={"appID": APP_ID}, timeout=HTTP_TIMEOUT_S)
    response.raise_for_status()
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.ParseFromString(response.content)
    return feed


def fresh_vehicles(feed, max_age_s):
    """Split a VehiclePositions feed into usable vehicles and counts of what was dropped.

    A position's age is measured against the feed's own header timestamp,
    not this computer's clock, so a wrong local clock can't make every
    vehicle look stale (or fresh).
    """
    feed_time = feed.header.timestamp
    kept = []
    n_stale = 0
    n_no_trip = 0

    for entity in feed.entity:
        if not entity.HasField("vehicle"):
            continue
        v = entity.vehicle
        if not v.HasField("trip") or not v.trip.trip_id:
            n_no_trip += 1  # not currently running a scheduled trip
            continue
        if feed_time - v.timestamp > max_age_s:
            n_stale += 1
            continue
        kept.append({
            "trip_id": v.trip.trip_id,
            "vehicle_id": v.vehicle.id,
            "stop_sequence": v.current_stop_sequence,
            "position_ts": v.timestamp,
        })

    return kept, n_stale, n_no_trip


def main():
    positions = fetch_feed(VEHICLE_POSITIONS_URL)
    updates = fetch_feed(TRIP_UPDATES_URL)

    kept, n_stale, n_no_trip = fresh_vehicles(positions, MAX_POSITION_AGE_S)

    print(f"position feed time: {positions.header.timestamp}")
    print(f"vehicles in feed:   {len(positions.entity)}")
    print(f"  kept:             {len(kept)}")
    print(f"  dropped (stale, older than {MAX_POSITION_AGE_S}s): {n_stale}")
    print(f"  dropped (no trip): {n_no_trip}")
    print(f"trip updates in feed: {len(updates.entity)}")


if __name__ == "__main__":
    main()
