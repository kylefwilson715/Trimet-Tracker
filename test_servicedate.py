from datetime import date, datetime, timezone

from servicedate import AGENCY_TZ, infer_service_date, service_day_start


def local(year, month, day, hour, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=AGENCY_TZ)


def test_after_midnight_trip_belongs_to_yesterday():
    # 12:30 am on Dec 12; trip scheduled 24:10:00 to 25:00:00
    now = local(2026, 12, 12, 0, 30)
    assert infer_service_date(now, 87000, 90000) == date(2026, 12, 11)


def test_daytime_trip_belongs_to_today():
    # 3:30 pm on Dec 12; trip scheduled 3:18 pm to about 4:13 pm
    now = local(2026, 12, 12, 15, 30)
    assert infer_service_date(now, 55080, 58000) == date(2026, 12, 12)


def test_late_bus_still_gets_the_right_date():
    # 4:35 pm: 59,700 s in, more than 25 minutes after the scheduled end
    now = local(2026, 12, 12, 16, 35)
    assert infer_service_date(now, 55080, 58000) == date(2026, 12, 12)


def test_no_date_fits_returns_none():
    # 3 am, but the trip runs mid-afternoon: nothing plausible
    now = local(2026, 12, 12, 3, 0)
    assert infer_service_date(now, 55080, 58000) is None


def test_normal_day_starts_at_local_midnight():
    # Dec 12 midnight PST is 08:00 UTC
    assert service_day_start(date(2026, 12, 12)) == datetime(
        2026, 12, 12, 8, 0, tzinfo=timezone.utc
    )


def test_daylight_saving_start_day_begins_at_11pm_the_night_before():
    # Clocks jump forward on Mar 14, 2027. Noon that day is 19:00 UTC, and
    # 12 real hours earlier is 07:00 UTC, which is 11 pm PST on Mar 13.
    start = service_day_start(date(2027, 3, 14))
    assert start == datetime(2027, 3, 14, 7, 0, tzinfo=timezone.utc)
    assert start.astimezone(AGENCY_TZ).hour == 23
