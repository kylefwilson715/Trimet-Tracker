from collections import defaultdict


def load_progress(cur, vehicles):
    """{(service_date, trip_id): (last_stop_sequence, seconds_since_last_seen)}
    for the trips in this cycle. The age is computed by the database, against
    its own clock, the same clock that wrote updated_at."""
    if not vehicles:
        return {}
    dates = sorted({v["service_date"] for v in vehicles})
    trips = sorted({v["trip_id"] for v in vehicles})
    cur.execute(
        """
        SELECT service_date, trip_id, last_stop_sequence,
               EXTRACT(epoch FROM now() - updated_at)
        FROM trip_progress
        WHERE service_date = ANY(%s) AND trip_id = ANY(%s)
        """,
        (dates, trips),
    )
    return {(d, t): (seq, float(age)) for d, t, seq, age in cur.fetchall()}


def schedule_sequences(cur, version_id, trip_ids):
    """{trip_id: [scheduled stop_sequence, ...]} in ascending order."""
    trip_ids = list(trip_ids)
    out = defaultdict(list)
    if not trip_ids:
        return out
    cur.execute(
        """
        SELECT trip_id, stop_sequence
        FROM stop_times
        WHERE version_id = %s AND trip_id = ANY(%s)
        ORDER BY trip_id, stop_sequence
        """,
        (version_id, trip_ids),
    )
    for trip_id, seq in cur.fetchall():
        out[trip_id].append(seq)
    return out


def write_updates(cur, version_id, arrivals, progress_writes):
    """Save frozen arrivals and trip progress.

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
            [(d, t, s, delay, version_id, vid) for d, t, s, delay, vid in arrivals],
        )
    if progress_writes:
        cur.executemany(
            """
            INSERT INTO trip_progress
                (service_date, trip_id, last_stop_sequence, vehicle_id)
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (service_date, trip_id) DO UPDATE SET
                last_stop_sequence = GREATEST(trip_progress.last_stop_sequence,
                                              EXCLUDED.last_stop_sequence),
                vehicle_id = EXCLUDED.vehicle_id,
                updated_at = now()
            """,
            progress_writes,
        )
