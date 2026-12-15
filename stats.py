"""Every statistic the site shows, in one place.

The API only calls these functions; no SQL lives in the route handlers. If
live queries ever get slow, this is the one module to change (for example,
to read from a nightly summary table instead).
"""

# Time windows, by SCHEDULED time in seconds since service-day start.
# GTFS times run past 24:00 for after-midnight trips, so "evening" has no
# upper bound and includes them. Trips scheduled before 6 am are in no window.
WINDOWS = {
    "am": (6 * 3600, 10 * 3600),        # 6–10 am
    "midday": (10 * 3600, 15 * 3600),   # 10 am–3 pm
    "pm": (15 * 3600, 19 * 3600),       # 3–7 pm
    "evening": (19 * 3600, None),       # 7 pm to end of service
}
DAY_TYPES = ("weekday", "weekend")

EARLY_S = -60          # TriMet's standard: no more than 1 minute early...
LATE_S = 300           # ...and no more than 5 minutes late
MIN_STOP_TRIPS = 25    # below this, the stop page falls back to the whole line
MIN_RANK_TRIPS = 50    # below this, a route isn't ranked on the overview


def _window_sql(window):
    """SQL condition and params limiting scheduled time to a window."""
    lo, hi = WINDOWS[window]
    if hi is None:
        return "COALESCE(st.departure_s, st.arrival_s) >= %s", [lo]
    return "COALESCE(st.departure_s, st.arrival_s) >= %s AND COALESCE(st.departure_s, st.arrival_s) < %s", [lo, hi]


def _day_sql(days):
    # isodow: 1 = Monday ... 7 = Sunday
    return ("EXTRACT(isodow FROM a.service_date) < 6" if days == "weekday"
            else "EXTRACT(isodow FROM a.service_date) >= 6")


# Every arrival joined to the schedule version it was measured against.
_ARRIVALS = """
    FROM stop_arrival a
    JOIN stop_times st ON st.version_id = a.version_id
                      AND st.trip_id = a.trip_id
                      AND st.stop_sequence = a.stop_sequence
    JOIN trips t ON t.version_id = a.version_id AND t.trip_id = a.trip_id
"""

_SUMMARY = f"""
    SELECT count(*),
           avg((a.delay_s > {LATE_S})::int),
           avg((a.delay_s < {EARLY_S})::int),
           avg((a.delay_s BETWEEN {EARLY_S} AND {LATE_S})::int),
           percentile_cont(0.5) WITHIN GROUP (ORDER BY a.delay_s)
               FILTER (WHERE a.delay_s > {LATE_S})
"""


def _pct(x):
    return None if x is None else round(100 * float(x), 1)


def _minutes(seconds):
    return None if seconds is None else round(float(seconds) / 60)


def _newest_version_with_route(cur, route_id):
    cur.execute("SELECT max(version_id) FROM routes WHERE route_id = %s", (route_id,))
    return cur.fetchone()[0]


def mode(route_type, long_name):
    """What kind of service a route is. GTFS route types are coarse: the
    Portland Streetcar is light rail (type 0) like MAX, so it's told apart
    by name."""
    if route_type == 0:
        return "streetcar" if (long_name or "").startswith("Portland Streetcar") else "max"
    return {2: "rail", 3: "bus", 6: "tram"}.get(route_type, "other")


def routes(cur):
    """Every route in the newest schedule, in TriMet's display order."""
    cur.execute(
        """
        SELECT route_id, route_short_name, route_long_name, route_type
        FROM routes
        WHERE version_id = (SELECT max(version_id) FROM schedule_version)
        ORDER BY route_sort_order NULLS LAST, route_id
        """
    )
    return [
        {
            "route_id": r,
            "name": short or long_,
            "long_name": long_,
            "mode": mode(rtype, long_),
        }
        for r, short, long_, rtype in cur.fetchall()
    ]


def directions(cur, route_id):
    """Each direction of a route, with its stops in the order the bus visits them.

    The stop list comes from the direction's longest trip in the newest
    schedule, since some trips run short. The name is TriMet's own, from
    route_directions; without one, the direction is named after that trip's
    last stop.
    """
    version = _newest_version_with_route(cur, route_id)
    if version is None:
        return None
    cur.execute(
        """
        SELECT DISTINCT ON (t.direction_id) t.direction_id, t.trip_id
        FROM trips t
        JOIN stop_times st ON st.version_id = t.version_id AND st.trip_id = t.trip_id
        WHERE t.version_id = %s AND t.route_id = %s
        GROUP BY t.direction_id, t.trip_id
        ORDER BY t.direction_id, count(*) DESC, t.trip_id
        """,
        (version, route_id),
    )
    out = []
    for direction_id, trip_id in cur.fetchall():
        cur.execute(
            """
            SELECT s.stop_id, s.stop_name
            FROM stop_times st
            JOIN stops s ON s.version_id = st.version_id AND s.stop_id = st.stop_id
            WHERE st.version_id = %s AND st.trip_id = %s
            ORDER BY st.stop_sequence
            """,
            (version, trip_id),
        )
        stops = [{"stop_id": sid, "name": name} for sid, name in cur.fetchall()]
        cur.execute(
            """
            SELECT direction_name FROM route_directions
            WHERE route_id = %s AND direction_id = %s
            ORDER BY version_id DESC LIMIT 1
            """,
            (route_id, direction_id),
        )
        named = cur.fetchone()
        out.append({
            "direction_id": direction_id,
            "headsign": (named[0] if named and named[0]
                         else f"To {stops[-1]['name']}" if stops else None),
            "stops": stops,
        })
    return out


def stop_stats(cur, route_id, direction_id, stop_id, days, window):
    """The rider sentence: how often this bus is late at this stop, and by how much.

    Uses every measured arrival at the stop. With fewer than MIN_STOP_TRIPS,
    falls back to the whole line in the same direction, days and window,
    measured at timepoints like the overview. scope says which one it is,
    or "none" if even the line has too little data.
    """
    win_sql, win_params = _window_sql(window)
    base = f"""
        {_SUMMARY}
        {_ARRIVALS}
        WHERE t.route_id = %s AND t.direction_id = %s
          AND {_day_sql(days)} AND {win_sql}
    """
    params = [route_id, direction_id, *win_params]

    cur.execute(base + " AND st.stop_id = %s", params + [stop_id])
    n, late, early, _on_time, late_median = cur.fetchone()
    if n >= MIN_STOP_TRIPS:
        scope = "stop"
    else:
        cur.execute(base + " AND st.timepoint = 1", params)
        n, late, early, _on_time, late_median = cur.fetchone()
        scope = "line" if n >= MIN_STOP_TRIPS else "none"

    if scope == "none":
        return {"scope": "none"}
    return {
        "scope": scope,
        "late_pct": _pct(late),
        "typical_late_min": _minutes(late_median),
        "early_pct": _pct(early),
    }


def overview(cur, month_start, window):
    """One calendar month, weekdays, at timepoints: systemwide on-time %, and
    routes with at least MIN_RANK_TRIPS trips ranked worst first."""
    win_sql, win_params = _window_sql(window)
    where = f"""
        WHERE a.service_date >= %s
          AND a.service_date < (%s::date + interval '1 month')
          AND {_day_sql('weekday')} AND {win_sql} AND st.timepoint = 1
    """
    params = [month_start, month_start, *win_params]

    cur.execute(f"{_SUMMARY} {_ARRIVALS} {where}", params)
    n, _late, _early, on_time, _ = cur.fetchone()

    cur.execute(
        f"""
        SELECT t.route_id, count(*),
               avg((a.delay_s BETWEEN {EARLY_S} AND {LATE_S})::int),
               avg((a.delay_s > {LATE_S})::int),
               avg((a.delay_s < {EARLY_S})::int)
        {_ARRIVALS} {where}
        GROUP BY t.route_id
        HAVING count(*) >= %s
        ORDER BY 3, t.route_id
        """,
        params + [MIN_RANK_TRIPS],
    )
    ranked = cur.fetchall()

    names = {r["route_id"]: r for r in routes(cur)}
    return {
        "on_time_pct": _pct(on_time) if n else None,
        "routes": [
            {
                "route_id": rid,
                "name": names.get(rid, {}).get("name", rid),
                "mode": names.get(rid, {}).get("mode"),
                "long_name": names.get(rid, {}).get("long_name"),
                "on_time_pct": _pct(on_t),
                "late_pct": _pct(late),
                "early_pct": _pct(early),
            }
            for rid, _n, on_t, late, early in ranked
        ],
    }
