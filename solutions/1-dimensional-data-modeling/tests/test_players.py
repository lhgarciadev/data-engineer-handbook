"""The cumulative table of players, on the real seasons of the course."""

from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]


def test_history_survives_the_years_without_games(all_seasons: psycopg.Connection) -> None:
    rows = all_seasons.execute(
        """
        SELECT current_season, cardinality(seasons), scoring_class::text, years_since_last_active, is_active
        FROM players
        WHERE player_name = 'Michael Jordan' AND current_season BETWEEN 1997 AND 2003
        ORDER BY current_season
        """
    ).fetchall()
    assert rows == [
        (1997, 2, "star", 0, True),
        (1998, 2, "star", 1, False),
        (1999, 2, "star", 2, False),
        (2000, 2, "star", 3, False),
        (2001, 3, "star", 0, True),
        (2002, 4, "good", 0, True),  # exactly 20 points: a star needs more
        (2003, 4, "good", 1, False),
    ]


def test_every_player_has_every_season_since_the_first(all_seasons: psycopg.Connection) -> None:
    wrong = all_seasons.execute(
        """
        WITH expected AS (
            SELECT concat_ws('|', p.player_name, p.draft_year, p.college) AS player_id, s.season
            FROM (
                SELECT player_name, draft_year, college, min(season) AS first
                FROM player_seasons
                GROUP BY player_name, draft_year, college
            ) AS p
            CROSS JOIN LATERAL generate_series(p.first, 2022) AS s (season)
        )
        SELECT count(*)
        FROM expected AS e
        FULL JOIN players AS p ON e.player_id = p.player_id AND e.season = p.current_season
        WHERE e.season IS NULL OR p.current_season IS NULL
        """
    ).fetchone()
    assert wrong == (0,)


def test_the_last_partition_gives_back_the_source(all_seasons: psycopg.Connection) -> None:
    """Fails if a statistic goes to the wrong field, as games do in the course's day 2 script."""
    rows = all_seasons.execute(
        """
        WITH stored AS (
            SELECT p.player_name, s.season, s.pts, s.ast, s.reb, s.weight
            FROM players AS p CROSS JOIN LATERAL unnest(p.seasons) AS s
            WHERE p.current_season = 2022
        ),
        source AS (SELECT player_name, season, pts, ast, reb, weight FROM player_seasons)
        SELECT
            (SELECT count(*) FROM stored),
            (SELECT count(*) FROM (SELECT * FROM source EXCEPT SELECT * FROM stored) AS missing)
        """
    ).fetchone()
    assert rows == (12_869, 0)


def test_rerun_replaces_the_season(players: psycopg.Connection) -> None:
    players.execute("CALL load_players(1996)")
    players.execute("CALL load_players(1997)")
    before = players.execute("SELECT p::text FROM players AS p ORDER BY 1").fetchall()
    players.execute("UPDATE players SET scoring_class = 'bad' WHERE current_season = 1997")
    players.execute("CALL load_players(1997)")
    assert players.execute("SELECT p::text FROM players AS p ORDER BY 1").fetchall() == before


def test_reloading_an_old_season_rebuilds_the_later_ones(players: psycopg.Connection) -> None:
    # A copy in the temporary schema hides the course table, which stays untouched.
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons WHERE season <= 1999")
    for season in range(1996, 2000):
        players.execute("CALL load_players(%s::integer)", [season])
    players.execute("UPDATE player_seasons SET pts = 10 WHERE player_name = 'Michael Jordan' AND season = 1997")
    players.execute("CALL load_players(1997)")
    rows = players.execute(
        """
        SELECT current_season, scoring_class::text, (seasons[2]).pts
        FROM players WHERE player_name = 'Michael Jordan' ORDER BY current_season
        """
    ).fetchall()
    assert rows == [(1996, "star", None), (1997, "bad", 10), (1998, "bad", 10), (1999, "bad", 10)]


def test_people_who_share_a_name_stay_apart(all_seasons: psycopg.Connection) -> None:
    rows = all_seasons.execute(
        """
        SELECT player_id, cardinality(seasons), (seasons[1]).pts::text
        FROM players
        WHERE player_name IN ('Patrick Ewing', 'Mike James') AND current_season = 2022
        ORDER BY player_id COLLATE "C"
        """
    ).fetchall()
    assert rows == [
        ("Mike James|Undrafted|Duquesne", 12, "2.8"),  # only the college tells the two apart
        ("Mike James|Undrafted|Lamar", 1, "9.3"),
        ("Patrick Ewing|1985|Georgetown", 6, "22.4"),  # only the draft year does
        ("Patrick Ewing|2008|Georgetown", 1, "0.4"),
    ]


def test_no_player_id_has_the_ages_of_two_people(all_seasons: psycopg.Connection) -> None:
    """The source's ages put one person's birth year up to 3 years apart. More than that is two people.

    It cannot see two people of a similar age, such as the two called Chris Wright.
    """
    mixed = all_seasons.execute(
        """
        SELECT p.player_id
        FROM players AS p
        CROSS JOIN LATERAL unnest(p.seasons) AS s
        INNER JOIN player_seasons AS ps ON p.player_name = ps.player_name AND s.season = ps.season
        WHERE p.current_season = 2022
        GROUP BY p.player_id
        HAVING max(ps.season - ps.age) - min(ps.season - ps.age) > 3
        """
    ).fetchall()
    assert mixed == []


def test_a_skipped_season_is_refused(players: psycopg.Connection) -> None:
    players.execute("CALL load_players(1996)")
    with pytest.raises(psycopg.errors.RaiseException, match="load season 1997 before season 1998"):
        players.execute("CALL load_players(1998)")


def test_a_skipped_season_is_refused_when_the_source_lost_the_old_ones(players: psycopg.Connection) -> None:
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons")
    players.execute("CALL load_players(1996)")
    players.execute("DELETE FROM player_seasons WHERE season < 1998")
    with pytest.raises(psycopg.errors.RaiseException, match="load season 1997 before season 1998"):
        players.execute("CALL load_players(1998)")


def test_a_player_without_a_full_identity_is_refused(players: psycopg.Connection) -> None:
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons WHERE season = 1996")
    players.execute("UPDATE player_seasons SET college = NULL WHERE player_name = 'Michael Jordan'")
    with pytest.raises(psycopg.errors.NotNullViolation, match='column "player_id"'):
        players.execute("CALL load_players(1996)")


def test_a_player_without_points_is_refused(players: psycopg.Connection) -> None:
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons WHERE season = 1996")
    players.execute("UPDATE player_seasons SET pts = NULL WHERE player_name = 'Michael Jordan'")
    with pytest.raises(psycopg.errors.NotNullViolation, match='column "scoring_class"'):
        players.execute("CALL load_players(1996)")


def test_a_repeated_player_in_a_season_is_refused(players: psycopg.Connection) -> None:
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons WHERE season = 1996")
    players.execute("INSERT INTO player_seasons SELECT * FROM player_seasons WHERE player_name = 'Michael Jordan'")
    with pytest.raises(psycopg.errors.UniqueViolation):
        players.execute("CALL load_players(1996)")


def test_the_backfill_reaches_the_last_season_of_the_source(players: psycopg.Connection) -> None:
    players.execute("CREATE TABLE player_seasons AS SELECT * FROM public.player_seasons WHERE season >= 2021")
    players.execute(
        "INSERT INTO player_seasons (player_name, draft_year, college, pts, season) VALUES ('A', '2023', 'B', 5, 2023)"
    )
    players.execute((SOLUTION / "backfill_players.sql").read_text())
    assert players.execute("SELECT min(current_season), max(current_season) FROM players").fetchone() == (2021, 2023)


def test_a_season_without_data_is_refused(all_seasons: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for season 2023"):
        all_seasons.execute("CALL load_players(2023)")
