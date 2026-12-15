import logging
import os
import time
from datetime import datetime, timedelta

import psycopg
from dotenv import load_dotenv

import load_gtfs
from servicedate import AGENCY_TZ

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)
LOAD_HOUR = 3            # 3:30 am Portland time: the fewest buses are running
LOAD_MINUTE = 30
RETRY_AFTER_S = 3600     # if a load fails, try again in an hour

log = logging.getLogger("loader")


def next_run(now):
    """The next LOAD_HOUR:LOAD_MINUTE in Portland, strictly after `now`."""
    local = now.astimezone(AGENCY_TZ)
    target = local.replace(hour=LOAD_HOUR, minute=LOAD_MINUTE, second=0, microsecond=0)
    if target <= local:
        # Build tomorrow's target from the date, not by adding 24 hours, so a
        # daylight saving change doesn't shift it to 2:30 or 4:30.
        tomorrow = (local + timedelta(days=1)).date()
        target = datetime(tomorrow.year, tomorrow.month, tomorrow.day,
                          LOAD_HOUR, LOAD_MINUTE, tzinfo=AGENCY_TZ)
    return target


def load_now():
    try:
        with psycopg.connect(DATABASE_URL) as conn:
            load_gtfs.run_once(conn)
        return True
    except Exception as exc:
        log.error("schedule load failed: %s: %s", type(exc).__name__, exc)
        return False


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Load once at startup, so a fresh server (or a long outage) never waits
    # until 3:30 am for its first schedule.
    ok = load_now()
    while True:
        now = datetime.now(AGENCY_TZ)
        if ok:
            wake = next_run(now)
        else:
            wake = now + timedelta(seconds=RETRY_AFTER_S)
        log.info("next schedule check at %s", wake.strftime("%Y-%m-%d %H:%M %Z"))
        time.sleep(max(0, (wake - datetime.now(AGENCY_TZ)).total_seconds()))
        ok = load_now()


if __name__ == "__main__":
    main()
