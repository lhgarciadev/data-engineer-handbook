"""The active days of each user and browser, on all the events: January 2023."""

from datetime import date
from pathlib import Path

import psycopg
import pytest

BACKFILL = Path(__file__).parents[1] / "backfill_user_devices_cumulated.sql"
FIRST, LAST = date(2023, 1, 1), date(2023, 1, 31)
CALL = "CALL load_user_devices_cumulated(%s)"

# Every snapshot, from the events and without the one of the day before.
EXPECTED = """
    WITH active AS (
        SELECT DISTINCT e.user_id, coalesce(d.browser_type, 'unknown') AS browser_type, e.event_time::date AS day
        FROM events AS e LEFT JOIN devices AS d USING (device_id) WHERE e.user_id IS NOT NULL
    )
    SELECT user_id, browser_type, array_agg(day ORDER BY day), snapshot::date
    FROM active INNER JOIN generate_series(%s::date, %s::date, interval '1 day') AS snapshot ON day <= snapshot
    GROUP BY user_id, browser_type, snapshot ORDER BY user_id, browser_type, snapshot
"""


def contents(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute(
        """
        SELECT user_id, browser_type, device_activity_datelist, snapshot_date
        FROM user_devices_cumulated ORDER BY user_id, browser_type, snapshot_date
        """
    ).fetchall()


def expected(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute(EXPECTED, [FIRST, LAST]).fetchall()


def test_a_device_has_one_browser(db: psycopg.Connection) -> None:
    """With two, an event would count as activity in both."""
    query = "SELECT count(*) FROM (SELECT DISTINCT device_id, browser_type FROM devices) AS d"
    assert db.execute(query).fetchone() == db.execute("SELECT count(DISTINCT device_id) FROM devices").fetchone()


def test_every_snapshot_is_the_history_until_that_day(january: psycopg.Connection) -> None:
    rows = contents(january)
    assert len(rows) == 25_961
    assert rows == expected(january)


def test_no_active_user_is_lost(january: psycopg.Connection) -> None:
    """4 users only have events without a device."""
    source = january.execute("SELECT count(DISTINCT user_id) FROM events").fetchone()
    assert source == (1431,)
    query = "SELECT count(DISTINCT user_id) FROM user_devices_cumulated WHERE snapshot_date = %s"
    assert january.execute(query, [LAST]).fetchone() == source


def test_a_day_without_events_keeps_the_lists(january: psycopg.Connection) -> None:
    query = """
        SELECT user_id, browser_type, device_activity_datelist FROM user_devices_cumulated
        WHERE snapshot_date = %s ORDER BY user_id, browser_type
    """
    before = january.execute(query, [date(2023, 1, 19)]).fetchall()
    assert len(before) == 1036
    assert january.execute(query, [date(2023, 1, 20)]).fetchall() == before


@pytest.mark.parametrize("day", [FIRST, date(2023, 1, 20), LAST])
def test_a_rerun_replaces_that_day_and_the_later_ones(january: psycopg.Connection, day: date) -> None:
    before = contents(january)
    january.execute(
        "UPDATE user_devices_cumulated SET device_activity_datelist = '{2000-01-01}' WHERE snapshot_date >= %s", [day]
    )
    january.execute("INSERT INTO user_devices_cumulated VALUES (0, 'Chrome', '{}', %s)", [LAST])  # not in the source
    january.execute(CALL, [day])
    assert contents(january) == before


def test_a_late_event_reaches_the_later_days(january: psycopg.Connection) -> None:
    before = expected(january)
    january.execute("INSERT INTO events (user_id, event_time) VALUES (1, '2023-01-20 10:00:00')")
    january.execute(CALL, [date(2023, 1, 20)])
    assert contents(january) == expected(january)
    assert len(expected(january)) == len(before) + 12  # from the 20th to the 31st


def test_a_skipped_day_fails(empty: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-01 before 2023-01-02"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 2)])
    empty.execute(CALL, [FIRST])
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 3)])


def test_a_day_skipped_at_the_start_fails(empty: psycopg.Connection) -> None:
    """The first days arrive when the table already starts on a later one."""
    empty.execute("CREATE TABLE late AS SELECT * FROM events WHERE event_time::date < '2023-01-05'")
    empty.execute("DELETE FROM events WHERE event_time::date < '2023-01-05'")
    empty.execute(CALL, [date(2023, 1, 5)])
    empty.execute("INSERT INTO events TABLE late")
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 3)])


def test_a_skipped_day_fails_without_the_old_events(empty: psycopg.Connection) -> None:
    empty.execute(CALL, [FIRST])
    empty.execute("DELETE FROM events WHERE event_time::date < '2023-01-03'")
    with pytest.raises(psycopg.errors.RaiseException, match="load 2023-01-02 before 2023-01-03"), empty.transaction():
        empty.execute(CALL, [date(2023, 1, 3)])


def test_a_day_that_has_not_arrived_fails(january: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for 2023-02-01"), january.transaction():
        january.execute(CALL, [date(2023, 2, 1)])


@pytest.mark.parametrize("lost", [date(2023, 1, 10), date(2023, 1, 21)])
def test_a_day_whose_events_were_lost_fails(january: psycopg.Connection, lost: date) -> None:
    """Also the day after the known gap, and when it is one of the later days that a reload rebuilds."""
    january.execute("DELETE FROM events WHERE event_time::date = %s", [lost])
    for day in (lost, date(2023, 1, 5)):
        with pytest.raises(psycopg.errors.RaiseException, match=f"no rows for {lost}"), january.transaction():
            january.execute(CALL, [day])


def test_a_device_that_is_not_in_devices_fails(january: psycopg.Connection) -> None:
    """Unknown is only for the events without a device."""
    january.execute("DELETE FROM devices")
    with pytest.raises(psycopg.errors.NotNullViolation), january.transaction():
        january.execute(CALL, [LAST])


def test_the_backfill_replaces_the_table(january: psycopg.Connection) -> None:
    before = contents(january)
    january.execute("INSERT INTO user_devices_cumulated VALUES (0, 'Chrome', '{}', '2022-12-31')")
    january.execute(BACKFILL.read_text())
    assert contents(january) == before


def test_an_empty_source_fails(january: psycopg.Connection) -> None:
    january.execute("DELETE FROM events")
    for sql in (BACKFILL.read_text(), "CALL load_user_devices_cumulated('2023-01-01')"):
        with pytest.raises(psycopg.errors.RaiseException, match="events has no rows"), january.transaction():
            january.execute(sql)
