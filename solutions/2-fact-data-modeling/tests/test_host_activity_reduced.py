"""The hits and visitors of each host by day, in monthly arrays, on all the events: January 2023."""

from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import psycopg
import pytest

BACKFILL = Path(__file__).parents[1] / "backfill_host_activity_reduced.sql"
CALL = "CALL load_host_activity_reduced(%s)"
STEPS = (
    "CREATE TABLE events AS SELECT * FROM public.events",
    "host_activity_reduced.sql",
    "load_host_activity_reduced.sql",
)
FIRST, GAP, LAST = date(2023, 1, 1), date(2023, 1, 20), date(2023, 1, 31)
ADMIN = "admin.zachwilson.tech"

# The month calculated at once: each host with each day, and a null when no host has events.
EXPECTED = """
    WITH hits AS (SELECT DISTINCT * FROM events),
    by_day AS (
        SELECT host, event_time::date AS day, count(*) AS hits, count(DISTINCT user_id) AS visitors
        FROM hits GROUP BY host, event_time::date
    )
    SELECT
        hosts.host,
        array_agg(CASE WHEN day IN (SELECT day FROM by_day) THEN coalesce(hits, 0) END ORDER BY day),
        array_agg(CASE WHEN day IN (SELECT day FROM by_day) THEN coalesce(visitors, 0) END ORDER BY day)
    FROM (SELECT DISTINCT host FROM events) AS hosts
    CROSS JOIN (SELECT generate_series(%s::date, %s::date, interval '1 day')::date AS day) AS days
    LEFT JOIN by_day USING (host, day)
    GROUP BY hosts.host ORDER BY hosts.host
"""


@pytest.fixture
def empty_reduced(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table and its load, on a copy that hides the course table."""
    return load_once(*STEPS)


@pytest.fixture
def january_reduced(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    return load_once(*STEPS, "backfill_host_activity_reduced.sql")


def contents(connection: psycopg.Connection, month: date = FIRST) -> list[tuple]:
    query = "SELECT host, hit_array, unique_visitors FROM host_activity_reduced WHERE month = %s ORDER BY host"
    return connection.execute(query, [month]).fetchall()


def expected(connection: psycopg.Connection) -> list[tuple]:
    return connection.execute(EXPECTED, [FIRST, LAST]).fetchall()


def test_every_event_is_counted_once(january_reduced: psycopg.Connection) -> None:
    """The source has 16,830 rows: every event twice."""
    query = "SELECT sum(hits)::integer FROM host_activity_reduced, unnest(hit_array) AS hits"
    assert january_reduced.execute(query).fetchone() == (8415,)


def test_only_exact_copies_are_removed(january_reduced: psycopg.Connection) -> None:
    """Two pages at the same time by the same user are two hits, and one visitor."""
    (_, hits, visitors) = contents(january_reduced)[0]
    january_reduced.execute(
        """
        INSERT INTO events (host, user_id, event_time, url)
        SELECT %s, 1, '2023-01-31 10:00:00', url FROM unnest(ARRAY['/', '/', '/blog', '/blog']) AS url
        """,
        [ADMIN],
    )
    january_reduced.execute(CALL, [LAST])
    (host, new_hits, new_visitors) = contents(january_reduced)[0]
    assert (host, new_hits[-1], new_visitors[-1]) == (ADMIN, hits[-1] + 2, visitors[-1] + 1)


def test_the_arrays_are_the_month_calculated_at_once(january_reduced: psycopg.Connection) -> None:
    rows = contents(january_reduced)
    assert [(len(hits), len(visitors)) for _, hits, visitors in rows] == [(31, 31)] * 3
    assert rows == expected(january_reduced)


def test_a_zero_a_null_and_a_day_with_only_anonymous_hits(january_reduced: psycopg.Connection) -> None:
    rows = january_reduced.execute(
        """
        SELECT day, hit_array[day], unique_visitors[day]
        FROM host_activity_reduced, unnest(ARRAY[8, 15, 20]) AS day WHERE host = %s ORDER BY day
        """,
        [ADMIN],
    ).fetchall()
    assert rows == [(8, 0, 0), (15, 1, 0), (20, None, None)]


def test_the_days_can_be_loaded_in_any_order(empty_reduced: psycopg.Connection) -> None:
    for ago in range(31):
        day = LAST - timedelta(days=ago)
        if day != GAP:
            empty_reduced.execute(CALL, [day])
    assert contents(empty_reduced) == expected(empty_reduced)


def test_a_skipped_day_is_a_null_and_does_not_move_the_others(empty_reduced: psycopg.Connection) -> None:
    """The first load of the month is not the first day either."""
    for day in (3, 5):
        empty_reduced.execute(CALL, [date(2023, 1, day)])
    assert contents(empty_reduced) == [
        (host, [None, None, hits[2], None, hits[4]], [None, None, visitors[2], None, visitors[4]])
        for host, hits, visitors in expected(empty_reduced)
    ]


def test_a_rerun_replaces_the_day(january_reduced: psycopg.Connection) -> None:
    before = contents(january_reduced)
    january_reduced.execute("UPDATE host_activity_reduced SET hit_array[8] = 99, unique_visitors[8] = 99")
    january_reduced.execute(  # a host that is not in the source, with hits only on that day
        """
        INSERT INTO host_activity_reduced
        SELECT month, 'not in the source', array_fill(0, ARRAY[7]) || 5 || array_fill(0, ARRAY[11]) || NULL, '{}'
        FROM host_activity_reduced WHERE host = %s
        """,
        [ADMIN],
    )
    january_reduced.execute(CALL, [date(2023, 1, 8)])
    assert contents(january_reduced) == before


def test_a_late_event_of_a_new_host_only_changes_its_day(january_reduced: psycopg.Connection) -> None:
    """The new host has a zero in the days loaded before, and a null in the gap."""
    before = contents(january_reduced)
    january_reduced.execute("INSERT INTO events (host, event_time) VALUES ('www.zz.new', '2023-01-10 10:00:00')")
    january_reduced.execute(CALL, [date(2023, 1, 10)])
    assert contents(january_reduced) == expected(january_reduced)
    assert contents(january_reduced)[:-1] == before


def test_another_month_is_another_row(january_reduced: psycopg.Connection) -> None:
    before = contents(january_reduced)
    january_reduced.execute(
        "INSERT INTO events (host, user_id, event_time) VALUES (%s, 1, '2023-02-01 10:00:00')", [ADMIN]
    )
    january_reduced.execute(CALL, [date(2023, 2, 1)])
    assert contents(january_reduced, date(2023, 2, 1)) == [(ADMIN, [1], [1])]
    assert contents(january_reduced) == before


@pytest.mark.parametrize("day", [GAP, date(2023, 2, 1)])
def test_a_day_without_events_fails(january_reduced: psycopg.Connection, day: date) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match=f"no rows for {day}"), january_reduced.transaction():
        january_reduced.execute(CALL, [day])


def test_an_event_without_a_host_fails(january_reduced: psycopg.Connection) -> None:
    january_reduced.execute("INSERT INTO events (event_time) VALUES ('2023-01-31 10:00:00')")
    with pytest.raises(psycopg.errors.NotNullViolation), january_reduced.transaction():
        january_reduced.execute(CALL, [LAST])


def test_the_backfill_replaces_the_table(january_reduced: psycopg.Connection) -> None:
    """The row is in a month without events, where no load would correct it."""
    before = contents(january_reduced)
    december = date(2022, 12, 1)
    january_reduced.execute(
        "INSERT INTO host_activity_reduced VALUES (%s, 'not in the source', '{1}', '{1}')", [december]
    )
    january_reduced.execute(BACKFILL.read_text())
    assert contents(january_reduced, december) == []
    assert contents(january_reduced) == before


@pytest.mark.parametrize("lost", [date(2023, 1, 10), date(2023, 1, 21)])
def test_the_backfill_fails_if_the_events_of_a_day_were_lost(january_reduced: psycopg.Connection, lost: date) -> None:
    """Only the known gap passes, and not the day after it."""
    january_reduced.execute("DELETE FROM events WHERE event_time::date = %s", [lost])
    with pytest.raises(psycopg.errors.RaiseException, match=f"no rows for {lost}"), january_reduced.transaction():
        january_reduced.execute(BACKFILL.read_text())


def test_the_backfill_loads_the_gap_if_its_events_arrive(january_reduced: psycopg.Connection) -> None:
    january_reduced.execute("INSERT INTO events (host, event_time) VALUES (%s, '2023-01-20 10:00:00')", [ADMIN])
    january_reduced.execute(BACKFILL.read_text())
    assert contents(january_reduced) == expected(january_reduced)
    assert [hits[19] for _, hits, _ in contents(january_reduced)] == [1, 0, 0]


def test_the_backfill_fails_with_an_empty_source(january_reduced: psycopg.Connection) -> None:
    january_reduced.execute("DELETE FROM events")
    with pytest.raises(psycopg.errors.RaiseException, match="events has no rows"), january_reduced.transaction():
        january_reduced.execute(BACKFILL.read_text())
