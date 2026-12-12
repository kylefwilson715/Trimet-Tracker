from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

AGENCY_TZ = ZoneInfo("America/Los_Angeles")

# A bus can run late (or early), so a trip is allowed to be "in progress"
# this far outside its scheduled first and last stop times.
MARGIN_S = 2 * 3600


def service_day_start(service_date):
    """The moment GTFS time zero falls on for a service date.

    GTFS defines it as "noon minus 12 hours" on that date, measured in real
    elapsed time. That is local midnight on most days, but on a daylight
    saving change day it isn't (the day has 23 or 25 hours), so the
    subtraction is done in UTC rather than on local clock time.
    """
    noon_local = datetime(
        service_date.year, service_date.month, service_date.day, 12, tzinfo=AGENCY_TZ
    )
    return noon_local.astimezone(timezone.utc) - timedelta(hours=12)


def infer_service_date(now, first_s, last_s, margin_s=MARGIN_S):
    """Work out which service date a running trip belongs to.

    now:      the current moment, as a timezone-aware datetime
    first_s:  the trip's first scheduled time, in seconds since service-day start
    last_s:   the trip's last scheduled time, in the same units

    Only two dates are plausible: today and yesterday (a trip that began
    before midnight is still part of yesterday's service day). Returns the
    one for which "now" falls inside the trip's scheduled span, widened by
    margin_s, or None if neither fits.
    """
    now_utc = now.astimezone(timezone.utc)
    today = now.astimezone(AGENCY_TZ).date()

    for candidate in (today, today - timedelta(days=1)):
        elapsed = (now_utc - service_day_start(candidate)).total_seconds()
        if first_s - margin_s <= elapsed <= last_s + margin_s:
            return candidate
    return None
