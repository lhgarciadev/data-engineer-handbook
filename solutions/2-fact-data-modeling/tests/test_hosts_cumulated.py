"""The active days of each host, on all the events: January 2023."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import psycopg
import pytest

BACKFILL = Path(__file__).parents[1] / "backfill_hosts_cumulated.sql"
CALL = "CALL load_hosts_cumulated(%s)"
STEPS = ("CREATE TABLE events AS SELECT * FROM public.events", "hosts_cumulated.sql", "load_hosts_cumulated.sql")
FIRST, LAST = date(2023, 1, 1), date(2023, 1, 31)
ADMIN = "admin.zachwilson.tech"

# Every snapshot, from the events and without the one of the day before.
EXPECTED = """
    WITH active AS (SELECT DISTINCT host, event_time::date AS day FROM events)
    SELECT host, array_agg(day ORDER BY day), snapshot::date
    FROM active INNER JOIN generate_series(%s::date, %s::date, interval '1 day') AS snapshot ON day <= snapshot
    GROUP BY host, snapshot ORDER BY host, snapshot
"""


@pytest.fixture
def empty(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table and its load, on a copy that hides the course table."""
    return load_once(*STEPS)


@pytest.fixture
def january(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    return load_once(*STEPS, "backfill_hosts_cumulated.sql")


def contents(connection: psycopg.Connection) -> list[tuple]:
    query = "SELECT host, host_activity_datelist, snapshot_date FROM hosts_cumulated ORDER BY host, snapshot_date"
    return connection.execute(query).fetchall()


def expected(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute(EXPECTED, [FIRST, LAST]).fetchall()


def test_every_snapshot_is_the_history_until_that_day(january: psycopg.Connection) -> None:
    rows = contents(january)
    assert len(rows) == 3 * 31
    assert rows == expected(january)


def test_a_host_misses_only_the_days_without_events(january: psycopg.Connection) -> None:
    """Two of its days only have events without a user, and they are not in this list."""
    missing = january.execute(
        """
        SELECT day::date FROM generate_series(%s::date, %s::date, interval '1 day') AS day
        EXCEPT
        SELECT unnest(host_activity_datelist) FROM hosts_cumulated WHERE host = %s AND snapshot_date = %s
        ORDER BY 1
        """,
        [FIRST, LAST, ADMIN, LAST],
    ).fetchall()
    assert missing == [(date(2023, 1, day),) for day in (8, 20, 21, 25)]


@pytest.mark.parametrize("day", [FIRST, date(2023, 1, 20), LAST])
def test_a_rerun_replaces_that_day_and_the_later_ones(january: psycopg.Connection, day: date) -> None:
    before = contents(january)
    january.execute(
        "UPDATE hosts_cumulated SET host_activity_datelist = '{2000-01-01}' WHERE snapshot_date >= %s", [day]
    )
    january.execute("INSERT INTO hosts_cumulated VALUES ('not in the source', '{}', %s)", [LAST])
    january.execute(CALL, [day])
    assert contents(january) == before


def test_a_late_event_reaches_the_later_days(january: psycopg.Connection) -> None:
    before = expected(january)
    january.execute("INSERT INTO events (host, event_time) VALUES ('new', '2023-01-20 10:00:00')")
    january.execute(CALL, [date(2023, 1, 20)])
    assert contents(january) == expected(january)
    assert len(expected(january)) == len(before) + 12  # from the 20th to the 31st


def test_a_skipped_day_fails(empty: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-01 before 2023-01-02"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 2)])
    empty.execute(CALL, [FIRST])
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 3)])


def test_a_day_that_has_not_arrived_fails(january: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for 2023-02-01"), january.transaction():
        january.execute(CALL, [date(2023, 2, 1)])


def test_a_day_whose_events_were_lost_fails(january: psycopg.Connection) -> None:
    """Also when it is one of the later days that a reload rebuilds."""
    january.execute("DELETE FROM events WHERE event_time::date = '2023-01-10'")
    for day in (date(2023, 1, 10), date(2023, 1, 5)):
        with pytest.raises(psycopg.errors.RaiseException, match="no rows for 2023-01-10"), january.transaction():
            january.execute(CALL, [day])


def test_an_event_without_a_host_fails(january: psycopg.Connection) -> None:
    january.execute("INSERT INTO events (event_time) VALUES ('2023-01-31 10:00:00')")
    with pytest.raises(psycopg.errors.NotNullViolation), january.transaction():
        january.execute(CALL, [LAST])


def test_the_backfill_replaces_the_table(january: psycopg.Connection) -> None:
    before = contents(january)
    january.execute("INSERT INTO hosts_cumulated VALUES ('not in the source', '{}', '2022-12-31')")
    january.execute(BACKFILL.read_text())
    assert contents(january) == before


def test_an_empty_source_fails(january: psycopg.Connection) -> None:
    january.execute("DELETE FROM events")
    for sql in (BACKFILL.read_text(), "CALL load_hosts_cumulated('2023-01-01')"):
        with pytest.raises(psycopg.errors.RaiseException, match="events has no rows"), january.transaction():
            january.execute(sql)
