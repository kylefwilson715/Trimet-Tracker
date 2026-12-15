def trip_spans(cur, trip_ids):
    """For each trip: the newest schedule version that contains it, and the
    trip's first and last scheduled time (seconds since service-day start)
    in that version.

    Returns {trip_id: (version_id, first_s, last_s)}. Looking the version up
    per trip, rather than always using the newest load, means a zip whose
    service hasn't started yet can't hide the trips that are running today:
    those are still found in the version that has them. Trips found in no
    version are absent from the result.
    """
    trip_ids = list(trip_ids)
    if not trip_ids:
        return {}
    cur.execute(
        """
        SELECT DISTINCT ON (trip_id)
               trip_id, version_id,
               min(COALESCE(departure_s, arrival_s)),
               max(COALESCE(arrival_s, departure_s))
        FROM stop_times
        WHERE trip_id = ANY(%s)
        GROUP BY trip_id, version_id
        ORDER BY trip_id, version_id DESC
        """,
        (trip_ids,),
    )
    return {t: (v, first_s, last_s) for t, v, first_s, last_s in cur.fetchall()}
