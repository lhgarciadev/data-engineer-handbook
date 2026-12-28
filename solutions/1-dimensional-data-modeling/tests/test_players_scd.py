"""The type 2 dimension of players, built from the whole history."""

from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]


@pytest.fixture
def scd(all_seasons: psycopg.Connection) -> psycopg.Connection:
    """The snapshot of 2021. players also has 2022, which the snapshot must not see."""
    for name in ("players_scd.sql", "load_players_scd.sql"):
        all_seasons.execute((SOLUTION / name).read_text())
    all_seasons.execute("CALL load_players_scd(2021)")
    return all_seasons


def test_retirement_and_return_are_separate_periods(scd: psycopg.Connection) -> None:
    rows = scd.execute(
        """
        SELECT scoring_class::text, is_active, start_season, end_season, current_season
        FROM players_scd WHERE player_name = 'Michael Jordan' ORDER BY start_season
        """
    ).fetchall()
    assert rows == [
        ("star", True, 1996, 1997, 2021),
        ("star", False, 1998, 2000, 2021),  # the course's query joins these three
        ("star", True, 2001, 2001, 2021),
        ("good", True, 2002, 2002, 2021),
        ("good", False, 2003, 2021, 2021),
    ]


def test_the_periods_give_back_every_season(scd: psycopg.Connection) -> None:
    """Expanded again, the periods are the same rows as players: no gap, no overlap, no wrong value."""
    rows = scd.execute(
        """
        WITH expanded AS (
            SELECT s.player_id, s.scoring_class, s.is_active, y.season
            FROM players_scd AS s CROSS JOIN LATERAL generate_series(s.start_season, s.end_season) AS y (season)
        ),
        source AS (
            SELECT player_id, scoring_class, is_active, current_season FROM players WHERE current_season <= 2021
        )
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
        FROM players_scd AS a
        INNER JOIN players_scd AS b ON a.player_id = b.player_id AND a.end_season + 1 = b.start_season
        WHERE a.scoring_class = b.scoring_class AND a.is_active = b.is_active
        """
    ).fetchone()
    assert repeated == (0,)


def test_rerun_replaces_only_its_snapshot(scd: psycopg.Connection) -> None:
    scd.execute("CALL load_players_scd(2020)")
    before = scd.execute("SELECT s::text FROM players_scd AS s ORDER BY 1").fetchall()
    # A wrong period that the right load does not produce: updating the matching rows would leave it there.
    scd.execute(
        """
        INSERT INTO players_scd
        SELECT player_id, player_name, scoring_class, is_active, 1900, 1900, current_season
        FROM players_scd WHERE player_name = 'Michael Jordan' AND current_season = 2021 AND start_season = 1996
        """
    )
    scd.execute("CALL load_players_scd(2021)")
    assert scd.execute("SELECT s::text FROM players_scd AS s ORDER BY 1").fetchall() == before


def test_nulls_are_refused(scd: psycopg.Connection) -> None:
    """In a period, a null would be neither equal to nor different from the next season."""
    for column in ("player_id", "scoring_class", "is_active", "start_season", "end_season", "current_season"):
        with pytest.raises(psycopg.errors.NotNullViolation, match=column), scd.transaction():
            scd.execute(f"UPDATE players_scd SET {column} = NULL WHERE player_name = 'Michael Jordan'")


def test_a_season_that_players_does_not_have_is_refused(scd: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for season 2023"):
        scd.execute("CALL load_players_scd(2023)")
