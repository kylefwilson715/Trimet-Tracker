from datetime import date

from google.transit import gtfs_realtime_pb2

from freeze import current_delay, delays_by_trip, plan_updates

D = date(2026, 12, 11)


def vehicle(trip_id="T1", seq=5, vid="v1"):
    return {"trip_id": trip_id, "service_date": D, "vehicle_id": vid, "stop_sequence": seq}


def seen(seq, age=30):
    """A progress entry: last stop sequence, and seconds since last seen."""
    return (seq, age)


SEQS = {"T1": [1, 2, 3, 4, 5, 6, 7, 8], "T2": [2, 3, 4, 5]}
DELAYS = {"T1": {s: 120 for s in range(1, 9)}, "T2": {s: -30 for s in range(2, 6)}}


def test_new_trip_is_noted_but_nothing_is_frozen():
    arrivals, writes, counts = plan_updates([vehicle(seq=5)], {}, DELAYS, SEQS)
    assert arrivals == []
    assert writes == [(D, "T1", 5, "v1")]
    assert counts["new_trip"] == 1


def test_moving_forward_freezes_stops_left_behind():
    progress = {(D, "T1"): seen(3)}
    arrivals, writes, counts = plan_updates([vehicle(seq=5)], progress, DELAYS, SEQS)
    # the bus left stops 3 and 4 behind; it is now at 5
    assert arrivals == [(D, "T1", 3, 120, "v1"), (D, "T1", 4, 120, "v1")]
    assert writes == [(D, "T1", 5, "v1")]
    assert counts["stops_frozen"] == 2 and counts["advanced"] == 1


def test_not_moving_freezes_nothing_but_refreshes_last_seen():
    for seq in (3, 2):  # same stop, or a lower one
        arrivals, writes, counts = plan_updates(
            [vehicle(seq=seq)], {(D, "T1"): seen(3)}, DELAYS, SEQS
        )
        assert arrivals == []
        assert writes == [(D, "T1", 3, "v1")]   # progress kept at 3, timestamp refreshed
        assert counts["not_moved"] == 1


def test_gaps_in_stop_sequences_are_respected():
    # T2's sequences start at 2 and the bus jumps from 2 to 5
    arrivals, _, _ = plan_updates([vehicle("T2", seq=5)], {(D, "T2"): seen(2)}, DELAYS, SEQS)
    assert [a[2] for a in arrivals] == [2, 3, 4]
    assert all(a[3] == -30 for a in arrivals)  # an early bus has a negative delay


def test_no_delay_data_does_not_advance_progress():
    arrivals, writes, counts = plan_updates([vehicle(seq=5)], {(D, "T1"): seen(3)}, {}, SEQS)
    assert arrivals == []
    assert writes == [(D, "T1", 3, "v1")]   # still at 3, so the next cycle freezes 3 and 4
    assert counts["no_delay_data"] == 1


def test_after_a_gap_nothing_is_guessed():
    # Last seen at stop 3 thirty-five minutes ago; now at stop 8. The stops in
    # between were passed while nobody was watching, so none are frozen.
    progress = {(D, "T1"): seen(3, age=35 * 60)}
    arrivals, writes, counts = plan_updates([vehicle(seq=8)], progress, DELAYS, SEQS)
    assert arrivals == []
    assert writes == [(D, "T1", 8, "v1")]   # re-baseline at the current stop
    assert counts["resumed_after_gap"] == 1 and counts["new_trip"] == 0


def test_a_missed_poll_is_not_a_gap():
    # 65 seconds: one poll missed, well inside the 120 s threshold
    progress = {(D, "T1"): seen(3, age=65)}
    arrivals, _, counts = plan_updates([vehicle(seq=5)], progress, DELAYS, SEQS)
    assert [a[2] for a in arrivals] == [3, 4]
    assert counts["resumed_after_gap"] == 0


def test_two_cars_on_one_trip_count_once():
    # A two-car MAX train: both cars report the same trip, slightly apart.
    cars = [vehicle(seq=5, vid="car-a"), vehicle(seq=6, vid="car-b")]
    arrivals, writes, counts = plan_updates(cars, {(D, "T1"): seen(3)}, DELAYS, SEQS)
    assert [a[2] for a in arrivals] == [3, 4, 5]          # each stop once
    assert writes == [(D, "T1", 6, "car-b")]               # the car furthest along
    assert counts["duplicate_vehicle"] == 1


def test_delay_falls_back_to_the_next_stop_with_one():
    assert current_delay({4: 60, 6: 90}, 3) == 60
    assert current_delay({4: 60, 6: 90}, 4) == 60
    assert current_delay({4: 60}, 5) is None


def test_reading_delays_from_a_trip_updates_feed():
    feed = gtfs_realtime_pb2.FeedMessage()
    feed.header.gtfs_realtime_version = "2.0"
    ent = feed.entity.add()
    ent.id = "x"
    ent.trip_update.trip.trip_id = "T1"
    a = ent.trip_update.stop_time_update.add()
    a.stop_sequence = 4
    a.arrival.delay = 286
    b = ent.trip_update.stop_time_update.add()
    b.stop_sequence = 5
    b.departure.delay = -40
    c = ent.trip_update.stop_time_update.add()
    c.stop_sequence = 6   # no delay at all: left out
    assert delays_by_trip(feed) == {"T1": {4: 286, 5: -40}}
