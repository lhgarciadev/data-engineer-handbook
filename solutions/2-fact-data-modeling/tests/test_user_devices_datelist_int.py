"""The active days as bits: some lists written by hand, and all of January 2023."""

from collections.abc import Callable
from datetime import date, timedelta

import psycopg
import pytest

LAST = date(2023, 1, 31)
DAYS_IN_LAST_WEEK = "bit_count(datelist_int & B'1111111'::bit(32))"


@pytest.fixture
def by_hand(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table of lists and the view."""
    return load_once("user_devices_cumulated.sql", "user_devices_datelist_int.sql")


@pytest.mark.parametrize(
    ("days_ago", "bits"),
    [
        ([0], "1" + "0" * 31),  # the course loses this one
        ([1], "01" + "0" * 30),
        ([31], "0" * 31 + "1"),
        ([32], "0" * 32),
        ([100, 64, 32, 2, 0], "101" + "0" * 29),
        ([1, 1], "01" + "0" * 30),  # with SUM, the day of the snapshot
        (range(31, -1, -1), "1" * 32),
        ([-1, 0], "1" + "0" * 31),  # a day after the snapshot is left out
        ([], None),
    ],
)
def test_each_day_has_its_bit(by_hand: psycopg.Connection, days_ago: list[int], bits: str | None) -> None:
    days = [LAST - timedelta(days=n) for n in days_ago]
    by_hand.execute("INSERT INTO user_devices_cumulated VALUES (1, 'Chrome', %s, %s)", [days, LAST])
    assert by_hand.execute("SELECT datelist_int::text FROM user_devices_datelist_int").fetchall() == [(bits,)]


def test_the_bits_give_back_every_list(january: psycopg.Connection) -> None:
    """All of January fits in 32 bits, so nothing is lost, in any snapshot."""
    january.execute(
        """
        CREATE TABLE from_bits AS
        SELECT
            user_id,
            browser_type,
            array(
                SELECT snapshot_date - n FROM generate_series(31, 0, -1) AS n WHERE get_bit(datelist_int, n) = 1
            ) AS device_activity_datelist,
            snapshot_date
        FROM user_devices_datelist_int
        """
    )
    assert january.execute("SELECT count(*) FROM from_bits").fetchone() == (25_961,)
    difference = "(TABLE from_bits EXCEPT TABLE user_devices_cumulated)"
    assert january.execute(difference).fetchall() == []


def test_the_users_of_the_last_week_are_those_of_the_events(january: psycopg.Connection) -> None:
    source = january.execute(
        "SELECT count(DISTINCT user_id) FROM events WHERE event_time::date BETWEEN '2023-01-25' AND %s", [LAST]
    ).fetchone()
    assert source == (551,)
    query = f"""
        SELECT count(DISTINCT user_id) FROM user_devices_datelist_int
        WHERE snapshot_date = %s AND {DAYS_IN_LAST_WEEK} > 0
    """
    assert january.execute(query, [LAST]).fetchone() == source


def test_the_browsers_of_a_user_join_without_repeating_days(january: psycopg.Connection) -> None:
    source = january.execute(
        "SELECT count(DISTINCT (user_id, event_time::date)) FROM events WHERE user_id IS NOT NULL"
    ).fetchone()
    assert source == (2626,)
    rows = january.execute(
        """
        SELECT sum(days)::integer, sum(added)::integer FROM (
            SELECT bit_count(bit_or(datelist_int)) AS days, sum(bit_count(datelist_int)) AS added
            FROM user_devices_datelist_int WHERE snapshot_date = %s GROUP BY user_id
        ) AS by_user
        """,
        [LAST],
    ).fetchone()
    assert rows == (2626, 2759)


def test_a_reload_reaches_the_bits(january: psycopg.Connection) -> None:
    january.execute("INSERT INTO events (user_id, event_time) VALUES (1, '2023-01-30 10:00:00')")
    january.execute("CALL load_user_devices_cumulated('2023-01-30')")
    rows = january.execute(
        "SELECT datelist_int::text FROM user_devices_datelist_int WHERE user_id = 1 ORDER BY snapshot_date"
    ).fetchall()
    assert rows == [("1" + "0" * 31,), ("01" + "0" * 30,)]
