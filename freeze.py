from collections import Counter


def delays_by_trip(feed):
    """Read a TripUpdates feed into {trip_id: {stop_sequence: delay_seconds}}.

    Only stops that actually carry a delay are included.
    """
    out = {}
    for entity in feed.entity:
        if not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        trip_id = update.trip.trip_id
        if not trip_id:
            continue
        by_seq = {}
        for stu in update.stop_time_update:
            if not stu.HasField("stop_sequence"):
                continue
            if stu.arrival.HasField("delay"):
                by_seq[stu.stop_sequence] = stu.arrival.delay
            elif stu.departure.HasField("delay"):
                by_seq[stu.stop_sequence] = stu.departure.delay
        out[trip_id] = by_seq
    return out


def current_delay(trip_delays, stop_sequence):
    """The delay the bus has right now: the feed's value at its current stop,
    or at the next stop that has one. None if the feed has nothing usable."""
    if stop_sequence in trip_delays:
        return trip_delays[stop_sequence]
    later = [s for s in trip_delays if s > stop_sequence]
    return trip_delays[min(later)] if later else None


def dedupe_vehicles(vehicles):
    """Keep one vehicle per (service_date, trip_id): the one furthest along.

    Several vehicles can report the same trip, e.g. each car of a two-car
    MAX train. Returns (vehicles, number_dropped).
    """
    best = {}
    for v in vehicles:
        key = (v["service_date"], v["trip_id"])
        if key not in best or v["stop_sequence"] > best[key]["stop_sequence"]:
            best[key] = v
    return list(best.values()), len(vehicles) - len(best)


def plan_updates(vehicles, progress, delays, schedule_seqs, max_progress_age_s=120):
    """Decide what to record this cycle. Pure: no database, no network.

    vehicles:       [{"trip_id", "service_date", "vehicle_id", "stop_sequence"}, ...]
    progress:       {(service_date, trip_id): (last_stop_sequence, seconds_since_last_seen)}
    delays:         {trip_id: {stop_sequence: delay_s}}   from the TripUpdates feed
    schedule_seqs:  {trip_id: [every scheduled stop_sequence, ascending]}
    max_progress_age_s: progress older than this is not trusted (see below)

    Returns (arrivals, progress_writes, counts):
      arrivals        [(service_date, trip_id, stop_sequence, delay_s, vehicle_id)]
      progress_writes [(service_date, trip_id, stop_sequence, vehicle_id)]

    Rules:
      - a trip seen for the first time is only noted, nothing is frozen, since
        nobody watched the bus pass the earlier stops
      - the same goes for a trip last seen more than max_progress_age_s ago:
        after a gap (laptop asleep, network down, restart) the stops passed
        during the gap were not observed, so they are not guessed at
      - when the stop sequence moves forward, every scheduled stop from the old
        position up to (not including) the new one is frozen at the bus's
        current delay
      - same or lower sequence: nothing is frozen
      - every trip seen this cycle gets a progress write, even one that didn't
        move, so "last seen" stays current while a bus waits at a stop
      - if there is no delay to record, progress is NOT advanced, so the next
        cycle still freezes those stops instead of losing them
    """
    counts = Counter()
    arrivals = []
    progress_writes = []

    vehicles, n_dupes = dedupe_vehicles(vehicles)
    counts["duplicate_vehicle"] = n_dupes

    for v in vehicles:
        d, trip, vid = v["service_date"], v["trip_id"], v["vehicle_id"]
        seq = v["stop_sequence"]
        entry = progress.get((d, trip))

        if entry is not None and entry[1] > max_progress_age_s:
            progress_writes.append((d, trip, seq, vid))
            counts["resumed_after_gap"] += 1
            continue

        if entry is None:
            progress_writes.append((d, trip, seq, vid))
            counts["new_trip"] += 1
            continue

        last = entry[0]

        if seq <= last:
            progress_writes.append((d, trip, last, vid))   # refresh "last seen"
            counts["not_moved"] += 1
            continue

        delay = current_delay(delays.get(trip, {}), seq)
        if delay is None:
            progress_writes.append((d, trip, last, vid))   # seen, but not advanced
            counts["no_delay_data"] += 1
            continue

        passed = [s for s in schedule_seqs.get(trip, []) if last <= s < seq]
        for s in passed:
            arrivals.append((d, trip, s, delay, vid))
        counts["stops_frozen"] += len(passed)
        counts["advanced"] += 1
        progress_writes.append((d, trip, seq, vid))

    return arrivals, progress_writes, counts
