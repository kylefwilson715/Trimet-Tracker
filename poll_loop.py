import logging
import os
import time

import psycopg
from dotenv import load_dotenv

import cycle

load_dotenv()
DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql://trimet:trimet@localhost:5432/trimet"
)
INTERVAL_S = float(os.environ.get("POLL_INTERVAL_S", "30"))

log = logging.getLogger("poller")


def record_poll(connect_fn, ok, duration_ms, stats=None, error=None):
    """Write one row to poll_log, on its own connection so that a failed
    poll can still be logged. If the log itself can't be written, say so and
    carry on: losing a log row must never stop data collection."""
    try:
        with connect_fn() as conn:
            conn.execute(
                """
                INSERT INTO poll_log
                    (ok, duration_ms, vehicles_used, stops_frozen, not_in_schedule, error)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    ok,
                    duration_ms,
                    stats["vehicles_used"] if stats else None,
                    stats["stops_frozen"] if stats else None,
                    stats["not_in_schedule"] if stats else None,
                    error,
                ),
            )
    except Exception as exc:
        log.warning("could not write poll_log: %s", exc)


def run_loop(connect_fn, cycle_fn, interval_s, max_cycles=None, sleep=time.sleep,
             clock=time.monotonic):
    """Run a cycle every interval_s seconds, forever (or max_cycles times).

    A failing cycle is logged and the loop carries on. The schedule is kept
    by wall-clock targets rather than "sleep 30 after each cycle", so a slow
    cycle doesn't make the whole schedule drift later and later.
    """
    conn = None
    next_run = clock()
    n = 0
    while max_cycles is None or n < max_cycles:
        n += 1
        started = clock()
        try:
            if conn is None or conn.closed:
                conn = connect_fn()
            stats = cycle_fn(conn)
            ms = int((clock() - started) * 1000)
            record_poll(connect_fn, True, ms, stats=stats)
            log.info(
                "ok %dms vehicles=%d advanced=%d frozen=%d stale=%d not_in_schedule=%d",
                ms, stats["vehicles_used"], stats["advanced"],
                stats["stops_frozen"], stats["stale"], stats["not_in_schedule"],
            )
        except Exception as exc:
            ms = int((clock() - started) * 1000)
            log.error("poll failed after %dms: %s: %s", ms, type(exc).__name__, exc)
            record_poll(connect_fn, False, ms, error=f"{type(exc).__name__}: {exc}"[:500])
            # Start the next attempt from a clean connection.
            try:
                if conn is not None:
                    conn.close()
            except Exception:
                pass
            conn = None

        next_run += interval_s
        delay = next_run - clock()
        if delay < 0:
            next_run = clock()  # fell behind: don't try to catch up with a burst
            delay = 0
        if max_cycles is None or n < max_cycles:
            sleep(delay)


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    log.info("starting; polling every %.0f seconds", INTERVAL_S)
    try:
        run_loop(lambda: psycopg.connect(DATABASE_URL), cycle.run_cycle, INTERVAL_S)
    except KeyboardInterrupt:
        log.info("stopped")


if __name__ == "__main__":
    main()
