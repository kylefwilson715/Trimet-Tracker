from collections import defaultdict


def load_progress(cur, vehicles, feed_now):
    """{(service_date, trip_id): (last_stop_sequence, seconds_since_last_seen)}
    for the trips in this cycle.

    The age is measured on TriMet's clock: feed_now (this cycle's feed header
    time) minus seen_at (the feed time when the trip was last seen). Neither
    this computer's clock nor the database's is involved, so a laptop or a
    Docker VM whose clock stalls during sleep can't make a long gap look short.
    A row with no seen_at (written before this column existed) counts as
    infinitely old, i.e. a gap."""
    if not vehicles:
        return {}
    dates = sorted({v["service_date"] for v in vehicles})
    trips = sorted({v["trip_id"] for v in vehicles})
    cur.execute(
        """
        SELECT service_date, trip_id, last_stop_sequence, seen_at
        FROM trip_progress
        WHERE service_date = ANY(%s) AND trip_id = ANY(%s)
        """,
        (dates, trips),
    )
    out = {}
    for d, t, seq, seen_at in cur.fetchall():
        age = float("inf") if seen_at is None else (feed_now - seen_at).total_seconds()
        out[(d, t)] = (seq, age)
    return out


def schedule_sequences(cur, trip_versions):
    """{trip_id: [scheduled stop_sequence, ...]} in ascending order, each trip
    read from its own schedule version ({trip_id: version_id})."""
    out = defaultdict(list)
    if not trip_versions:
        return out
    trips = list(trip_versions)
    versions = [trip_versions[t] for t in trips]
    cur.execute(
        """
        SELECT st.trip_id, st.stop_sequence
        FROM stop_times st
        JOIN unnest(%s::text[], %s::int[]) AS want(trip_id, version_id)
          ON st.trip_id = want.trip_id AND st.version_id = want.version_id
        ORDER BY st.trip_id, st.stop_sequence
        """,
        (trips, versions),
    )
    for trip_id, seq in cur.fetchall():
        out[trip_id].append(seq)
    return out


def write_updates(cur, trip_versions, arrivals, progress_writes, feed_now):
    """Save frozen arrivals and trip progress. Each arrival is tagged with the
    schedule version its trip was measured against ({trip_id: version_id}).

    Frozen arrivals are never overwritten (ON CONFLICT DO NOTHING), and a
    trip's progress can only move forward (GREATEST).
    """
    if arrivals:
        cur.executemany(
            """
            INSERT INTO stop_arrival
                (service_date, trip_id, stop_sequence, delay_s, version_id, vehicle_id)
            VALUES (%s, %s, %s, %s, %s, %s)
            ON CONFLICT DO NOTHING
            """,
            [(d, t, s, delay, trip_versions[t], vid) for d, t, s, delay, vid in arrivals],
        )
    if progress_writes:
        cur.executemany(
            """
            INSERT INTO trip_progress
                (service_date, trip_id, last_stop_sequence, vehicle_id, seen_at)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (service_date, trip_id) DO UPDATE SET
                last_stop_sequence = GREATEST(trip_progress.last_stop_sequence,
                                              EXCLUDED.last_stop_sequence),
                vehicle_id = EXCLUDED.vehicle_id,
                seen_at = EXCLUDED.seen_at,
                updated_at = now()
            """,
            [w + (feed_now,) for w in progress_writes],
        )
