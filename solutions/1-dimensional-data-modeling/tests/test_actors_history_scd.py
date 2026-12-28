"""The type 2 dimension of actors, on the real films up to 1982: the full load and the incremental one."""

from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]


@pytest.fixture
def scd(all_years: psycopg.Connection) -> psycopg.Connection:
    """The snapshot of 1981. actors also has 1982, which the snapshot must not see."""
    for name in ("actors_history_scd.sql", "load_actors_history_scd.sql", "load_actors_history_scd_incremental.sql"):
        all_years.execute((SOLUTION / name).read_text())
    all_years.execute("CALL load_actors_history_scd(1981)")
    return all_years


def snapshot(connection: psycopg.Connection, year: int) -> list[tuple]:
    query = "SELECT s::text FROM actors_history_scd AS s WHERE current_year = %s ORDER BY 1"
    return connection.execute(query, [year]).fetchall()


def damage(connection: psycopg.Connection, year: int) -> None:
    """Wrong values, and a period that no right load produces."""
    connection.execute("UPDATE actors_history_scd SET quality_class = 'bad' WHERE current_year = %s", [year])
    connection.execute(
        """
        INSERT INTO actors_history_scd
        SELECT actorid, actor, quality_class, is_active, 1900, 1900, current_year
        FROM actors_history_scd WHERE actor = 'Al Pacino' AND current_year = %s AND start_date = 1971
        """,
        [year],
    )


def test_a_change_of_class_or_activity_opens_a_period(scd: psycopg.Connection) -> None:
    rows = scd.execute(
        """
        SELECT quality_class::text, is_active, start_date, end_date
        FROM actors_history_scd WHERE actor = 'Al Pacino' AND current_year = 1981 ORDER BY start_date
        """
    ).fetchall()
    assert rows == [
        ("good", True, 1971, 1971),
        ("star", True, 1972, 1972),
        ("good", True, 1973, 1973),
        ("star", True, 1974, 1974),
        ("good", True, 1975, 1975),
        ("good", False, 1976, 1976),  # only is_active changes
        ("bad", True, 1977, 1977),
        ("bad", False, 1978, 1978),
        ("good", True, 1979, 1979),
        ("average", True, 1980, 1980),
        ("average", False, 1981, 1981),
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
    for column in ("actorid", "quality_class", "is_active", "start_date", "end_date", "current_year"):
        with pytest.raises(psycopg.errors.NotNullViolation, match=f'column "{column}"'), scd.transaction():
            scd.execute(f"UPDATE actors_history_scd SET {column} = NULL WHERE actor = 'Al Pacino'")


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
    previous = snapshot(scd, 1981)
    scd.execute(f"CALL {load}(1982)")
    first = snapshot(scd, 1982)
    damage(scd, 1982)
    scd.execute(f"CALL {load}(1982)")
    assert snapshot(scd, 1982) == first
    assert snapshot(scd, 1981) == previous


@pytest.mark.parametrize("load", ["load_actors_history_scd", "load_actors_history_scd_incremental"])
def test_a_year_that_actors_does_not_have_is_refused(scd: psycopg.Connection, load: str) -> None:
    scd.execute("CALL load_actors_history_scd(1982)")
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for year 1983"):
        scd.execute(f"CALL {load}(1983)")


def test_the_incremental_load_needs_the_previous_snapshot(scd: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="load snapshot 1979 before snapshot 1980"):
        scd.execute("CALL load_actors_history_scd_incremental(1980)")
