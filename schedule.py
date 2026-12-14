def current_version_id(cur):
    """The schedule version to measure against: the most recently loaded one."""
    cur.execute("SELECT max(version_id) FROM schedule_version")
    return cur.fetchone()[0]


def trip_spans(cur, version_id, trip_ids):
    """First and last scheduled time (seconds since service-day start) per trip.

    One query for all the trips at once, not one per trip. Returns
    {trip_id: (first_s, last_s)}. Trips that aren't in the schedule are
    simply absent from the result, and the caller decides what to do.
    """
    trip_ids = list(trip_ids)
    if not trip_ids:
        return {}
    cur.execute(
        """
        SELECT trip_id,
               min(COALESCE(departure_s, arrival_s)),
               max(COALESCE(arrival_s, departure_s))
        FROM stop_times
        WHERE version_id = %s AND trip_id = ANY(%s)
        GROUP BY trip_id
        """,
        (version_id, trip_ids),
    )
    return {trip_id: (first_s, last_s) for trip_id, first_s, last_s in cur.fetchall()}
