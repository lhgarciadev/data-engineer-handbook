"""The type 2 dimension of actors, on the real films up to 1982: the full load and the incremental one."""

from collections.abc import Callable

import psycopg
import pytest


@pytest.fixture
def scd(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The snapshot of 1981. actors also has 1982, which the snapshot must not see."""
    return load_once(
        "CREATE TABLE actor_films AS SELECT * FROM public.actor_films WHERE year <= 1982",
        "actors.sql",
        "load_actors.sql",
        "backfill_actors.sql",
        "actors_history_scd.sql",
        "load_actors_history_scd.sql",
        "load_actors_history_scd_incremental.sql",
        "CALL load_actors_history_scd(1981)",
    )


def snapshot(connection: psycopg.Connection, year: int) -> list[tuple]:
    query = "SELECT s::text FROM actors_history_scd AS s WHERE current_year = %s ORDER BY 1"
    return connection.execute(query, [year]).fetchall()


def test_a_change_of_class_or_activity_opens_a_period(scd: psycopg.Connection) -> None:
    rows = scd.execute(
        """
        SELECT quality_class::text, is_active, start_date, end_date
        FROM actors_history_scd WHERE actor = 'Jane Fonda' AND current_year = 1981 ORDER BY start_date
        """
    ).fetchall()
    assert rows == [
        ("good", True, 1971, 1971),
        ("average", True, 1972, 1972),
        ("bad", True, 1973, 1973),
        ("bad", False, 1974, 1975),  # without looking at is_active, the periods around this one would be joined
        ("bad", True, 1976, 1976),
        ("average", True, 1977, 1981),
    ]


def test_the_periods_give_back_every_year(scd: psycopg.Connection) -> None:
    """Expanded again, the periods are the same rows as actors: no gap, no overlap, no wrong value."""
    rows = scd.execute(
        """
        WITH expanded AS (
            SELECT s.actorid, s.quality_class, s.is_active, y.year
            FROM actors_history_scd AS s CROSS JOIN LATERAL generate_series(s.start_date, s.end_date) AS y (year)
        ),
        source AS (SELECT actorid, quality_class, is_active, current_year FROM actors WHERE current_year <= 1981)
        SELECT
            (SELECT count(*) FROM expanded) - (SELECT count(*) FROM source),
            (SELECT count(*) FROM (SELECT * FROM source EXCEPT SELECT * FROM expanded) AS missing)
        """
    ).fetchone()
    assert rows == (0, 0)


def test_consecutive_periods_are_different(scd: psycopg.Connection) -> None:
    """Fails if a period is cut without a change, which the expanded rows cannot show."""
    repeated = scd.execute(
        """
        SELECT count(*)
        FROM actors_history_scd AS a
        INNER JOIN actors_history_scd AS b ON a.actorid = b.actorid AND a.end_date + 1 = b.start_date
        WHERE a.quality_class = b.quality_class AND a.is_active = b.is_active
        """
    ).fetchone()
    assert repeated == (0,)


def test_nulls_are_refused(scd: psycopg.Connection) -> None:
    for column in ("actorid", "actor", "quality_class", "is_active", "start_date", "end_date", "current_year"):
        with pytest.raises(psycopg.errors.NotNullViolation, match=f'column "{column}"'), scd.transaction():
            scd.execute(f"UPDATE actors_history_scd SET {column} = NULL WHERE actor = 'Jane Fonda'")


def test_the_incremental_load_gives_the_same_as_the_full_one(scd: psycopg.Connection) -> None:
    scd.execute("CALL load_actors_history_scd(1982)")
    full = snapshot(scd, 1982)
    scd.execute("DELETE FROM actors_history_scd WHERE current_year = 1982")
    scd.execute("DELETE FROM actors WHERE current_year < 1982")  # it must not need the old years
    scd.execute("CALL load_actors_history_scd_incremental(1982)")
    assert snapshot(scd, 1982) == full


def test_year_by_year_ends_in_the_same_place(scd: psycopg.Connection) -> None:
    full = snapshot(scd, 1981)
    scd.execute("TRUNCATE actors_history_scd")
    scd.execute("CALL load_actors_history_scd(1970)")
    for year in range(1971, 1982):
        scd.execute("CALL load_actors_history_scd_incremental(%s::integer)", [year])
    assert snapshot(scd, 1981) == full


@pytest.mark.parametrize("load", ["load_actors_history_scd", "load_actors_history_scd_incremental"])
def test_rerun_replaces_only_its_snapshot(scd: psycopg.Connection, load: str) -> None:
    """The one before and the one after must stay."""
    scd.execute("CALL load_actors_history_scd(1980)")
    scd.execute("CALL load_actors_history_scd(1982)")
    before = scd.execute("SELECT s::text FROM actors_history_scd AS s ORDER BY 1").fetchall()
    scd.execute("UPDATE actors_history_scd SET quality_class = 'bad' WHERE current_year = 1981")
    # A wrong period that the right load does not produce: updating the matching rows would leave it there.
    scd.execute(
        """
        INSERT INTO actors_history_scd
        SELECT actorid, actor, quality_class, is_active, 1900, 1900, current_year
        FROM actors_history_scd WHERE actor = 'Jane Fonda' AND current_year = 1981 AND start_date = 1971
        """
    )
    scd.execute(f"CALL {load}(1981)")
    assert scd.execute("SELECT s::text FROM actors_history_scd AS s ORDER BY 1").fetchall() == before


def test_a_repeated_period_is_refused(scd: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.UniqueViolation):
        scd.execute("INSERT INTO actors_history_scd SELECT * FROM actors_history_scd WHERE actor = 'Jane Fonda'")


@pytest.mark.parametrize("load", ["load_actors_history_scd", "load_actors_history_scd_incremental"])
def test_a_year_that_actors_does_not_have_is_refused(scd: psycopg.Connection, load: str) -> None:
    scd.execute("CALL load_actors_history_scd(1982)")
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for year 1983"):
        scd.execute(f"CALL {load}(1983)")


def test_the_incremental_load_needs_the_previous_snapshot(scd: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="load snapshot 1979 before snapshot 1980"):
        scd.execute("CALL load_actors_history_scd_incremental(1980)")
