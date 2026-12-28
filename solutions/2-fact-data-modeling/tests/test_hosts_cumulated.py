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
def empty_hosts(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table and its load, on a copy that hides the course table."""
    return load_once(*STEPS)


@pytest.fixture
def january_hosts(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    return load_once(*STEPS, "backfill_hosts_cumulated.sql")


def contents(connection: psycopg.Connection) -> list[tuple]:
    query = "SELECT host, host_activity_datelist, snapshot_date FROM hosts_cumulated ORDER BY host, snapshot_date"
    return connection.execute(query).fetchall()


def expected(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute(EXPECTED, [FIRST, LAST]).fetchall()


def test_every_event_has_a_time_and_a_host(db: psycopg.Connection) -> None:
    """An event without a time belongs to no day, so the loads of this module would leave it out without an error."""
    query = "SELECT count(*) FROM events WHERE event_time IS NULL OR host IS NULL"
    assert db.execute(query).fetchone() == (0,)


def test_every_snapshot_is_the_history_until_that_day(january_hosts: psycopg.Connection) -> None:
    rows = contents(january_hosts)
    assert len(rows) == 3 * 31
    assert rows == expected(january_hosts)


def test_a_host_misses_only_the_days_without_events(january_hosts: psycopg.Connection) -> None:
    """Two of its days only have events without a user, and they are not in this list."""
    missing = january_hosts.execute(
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
def test_a_rerun_replaces_that_day_and_the_later_ones(january_hosts: psycopg.Connection, day: date) -> None:
    before = contents(january_hosts)
    january_hosts.execute(
        "UPDATE hosts_cumulated SET host_activity_datelist = '{2000-01-01}' WHERE snapshot_date >= %s", [day]
    )
    january_hosts.execute("INSERT INTO hosts_cumulated VALUES ('not in the source', '{}', %s)", [LAST])
    january_hosts.execute(CALL, [day])
    assert contents(january_hosts) == before


def test_a_late_event_reaches_the_later_days(january_hosts: psycopg.Connection) -> None:
    before = expected(january_hosts)
    january_hosts.execute("INSERT INTO events (host, event_time) VALUES ('new', '2023-01-20 10:00:00')")
    january_hosts.execute(CALL, [date(2023, 1, 20)])
    assert contents(january_hosts) == expected(january_hosts)
    assert len(expected(january_hosts)) == len(before) + 12  # from the 20th to the 31st


def test_a_skipped_day_fails(empty_hosts: psycopg.Connection) -> None:
    with (
        pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-01 before 2023-01-02"),
        empty_hosts.transaction(),
    ):
        empty_hosts.execute(CALL, [date(2023, 1, 2)])
    empty_hosts.execute(CALL, [FIRST])
    with (
        pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"),
        empty_hosts.transaction(),
    ):
        empty_hosts.execute(CALL, [date(2023, 1, 3)])


def test_a_day_skipped_at_the_start_fails(empty_hosts: psycopg.Connection) -> None:
    """The first days arrive when the table already starts on a later one."""
    empty_hosts.execute("CREATE TABLE late AS SELECT * FROM events WHERE event_time::date < '2023-01-05'")
    empty_hosts.execute("DELETE FROM events WHERE event_time::date < '2023-01-05'")
    empty_hosts.execute(CALL, [date(2023, 1, 5)])
    empty_hosts.execute("INSERT INTO events TABLE late")
    with (
        pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"),
        empty_hosts.transaction(),
    ):
        empty_hosts.execute(CALL, [date(2023, 1, 3)])


def test_a_skipped_day_fails_without_the_old_events(empty_hosts: psycopg.Connection) -> None:
    empty_hosts.execute(CALL, [FIRST])
    empty_hosts.execute("DELETE FROM events WHERE event_time::date < '2023-01-03'")
    with (
        pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"),
        empty_hosts.transaction(),
    ):
        empty_hosts.execute(CALL, [date(2023, 1, 3)])


def test_a_day_that_has_not_arrived_fails(january_hosts: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for 2023-02-01"), january_hosts.transaction():
        january_hosts.execute(CALL, [date(2023, 2, 1)])


@pytest.mark.parametrize("lost", [date(2023, 1, 10), date(2023, 1, 21)])
def test_a_day_whose_events_were_lost_fails(january_hosts: psycopg.Connection, lost: date) -> None:
    """Also the day after the known gap, and when it is one of the later days that a reload rebuilds."""
    january_hosts.execute("DELETE FROM events WHERE event_time::date = %s", [lost])
    for day in (lost, date(2023, 1, 5)):
        with pytest.raises(psycopg.errors.RaiseException, match=f"no rows for {lost}"), january_hosts.transaction():
            january_hosts.execute(CALL, [day])


def test_an_event_without_a_host_fails(january_hosts: psycopg.Connection) -> None:
    january_hosts.execute("INSERT INTO events (event_time) VALUES ('2023-01-31 10:00:00')")
    with pytest.raises(psycopg.errors.NotNullViolation), january_hosts.transaction():
        january_hosts.execute(CALL, [LAST])


def test_the_backfill_replaces_the_table(january_hosts: psycopg.Connection) -> None:
    before = contents(january_hosts)
    january_hosts.execute("INSERT INTO hosts_cumulated VALUES ('not in the source', '{}', '2022-12-31')")
    january_hosts.execute(BACKFILL.read_text())
    assert contents(january_hosts) == before


def test_an_empty_source_fails(january_hosts: psycopg.Connection) -> None:
    january_hosts.execute("DELETE FROM events")
    for sql in (BACKFILL.read_text(), "CALL load_hosts_cumulated('2023-01-01')"):
        with pytest.raises(psycopg.errors.RaiseException, match="events has no rows"), january_hosts.transaction():
            january_hosts.execute(sql)
