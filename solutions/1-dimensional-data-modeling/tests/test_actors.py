"""The cumulative table of actors, on the real films up to 1982. The full load takes 7 seconds."""

from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]


@pytest.fixture
def actors(db: psycopg.Connection) -> psycopg.Connection:
    """The empty table, its load, and a copy of the films that hides the course table."""
    db.execute("CREATE TABLE actor_films AS SELECT * FROM public.actor_films WHERE year <= 1982")
    for name in ("actors.sql", "load_actors.sql"):
        db.execute((SOLUTION / name).read_text())
    return db


@pytest.fixture
def all_years(actors: psycopg.Connection) -> psycopg.Connection:
    actors.execute((SOLUTION / "backfill_actors.sql").read_text())
    return actors


def test_films_add_up_and_the_class_survives_the_years_without_them(all_years: psycopg.Connection) -> None:
    rows = all_years.execute(
        """
        SELECT current_year, cardinality(films), quality_class::text, is_active
        FROM actors WHERE actor = 'Al Pacino' AND current_year BETWEEN 1972 AND 1979 ORDER BY current_year
        """
    ).fetchall()
    assert rows == [
        (1972, 2, "star", True),
        (1973, 4, "good", True),  # two films in one year: one row, with their average
        (1974, 5, "star", True),
        (1975, 6, "good", True),  # exactly 8: a star needs more
        (1976, 6, "good", False),
        (1977, 7, "bad", True),
        (1978, 7, "bad", False),
        (1979, 8, "good", True),
    ]


def test_the_average_is_exact(all_years: psycopg.Connection) -> None:
    """The average of 3.9 and 8.1 is 6, which is bad. As REAL it is 6.0000002, which would be average."""
    row = all_years.execute(
        "SELECT quality_class::text FROM actors WHERE actor = 'James Hong' AND current_year = 1982"
    ).fetchone()
    assert row == ("bad",)


def test_an_average_of_exactly_7_is_not_good(all_years: psycopg.Connection) -> None:
    row = all_years.execute(
        """
        SELECT a.quality_class::text, (SELECT avg(f.rating::numeric) = 7 FROM actor_films AS f
            WHERE f.actorid = a.actorid AND f.year = a.current_year)
        FROM actors AS a WHERE a.actorid = 'nm0000001' AND a.current_year = 1974
        """
    ).fetchone()
    assert row == ("average", True)


def test_every_actor_has_every_year_since_the_first(all_years: psycopg.Connection) -> None:
    wrong = all_years.execute(
        """
        WITH expected AS (
            SELECT f.actorid, y.year
            FROM (SELECT actorid, min(year) AS first FROM actor_films GROUP BY actorid) AS f
            CROSS JOIN LATERAL generate_series(f.first, 1982) AS y (year)
        )
        SELECT count(*)
        FROM expected AS e
        FULL JOIN actors AS a ON e.actorid = a.actorid AND e.year = a.current_year
        WHERE e.year IS NULL OR a.current_year IS NULL
        """
    ).fetchone()
    assert wrong == (0,)


def test_the_last_partition_gives_back_the_source(all_years: psycopg.Connection) -> None:
    extra, missing = all_years.execute(
        """
        WITH stored AS (
            SELECT a.actorid, a.actor, f.film, f.votes, f.rating, f.filmid
            FROM actors AS a CROSS JOIN LATERAL unnest(a.films) AS f
            WHERE a.current_year = 1982
        ),
        source AS (SELECT actorid, actor, film, votes, rating, filmid FROM actor_films)
        SELECT
            (SELECT count(*) FROM stored) - (SELECT count(*) FROM source),
            (SELECT count(*) FROM (SELECT * FROM source EXCEPT SELECT * FROM stored) AS missing)
        """
    ).fetchone()
    assert (extra, missing) == (0, 0)


def test_actors_who_share_a_name_stay_apart(actors: psycopg.Connection) -> None:
    actors.execute("UPDATE actor_films SET actor = 'Al Pacino' WHERE actor = 'James Hong'")
    actors.execute((SOLUTION / "backfill_actors.sql").read_text())
    rows = actors.execute(
        """
        SELECT cardinality(a.films) = (SELECT count(*) FROM actor_films AS f WHERE f.actorid = a.actorid)
        FROM actors AS a WHERE a.actor = 'Al Pacino' AND a.current_year = 1982
        """
    ).fetchall()
    assert rows == [(True,), (True,)]


def test_reloading_an_old_year_rebuilds_the_later_ones(all_years: psycopg.Connection) -> None:
    """Al Pacino has no films in 1976, so that year must take the class of the corrected 1975."""
    all_years.execute("UPDATE actor_films SET rating = 5 WHERE actor = 'Al Pacino' AND year = 1975")
    all_years.execute("CALL load_actors(1975)")
    rows = all_years.execute(
        """
        SELECT current_year, quality_class::text, (films[6]).rating
        FROM actors WHERE actor = 'Al Pacino' AND current_year IN (1974, 1975, 1976) ORDER BY current_year
        """
    ).fetchall()
    assert rows == [(1974, "star", None), (1975, "bad", 5), (1976, "bad", 5)]
    assert all_years.execute("SELECT max(current_year) FROM actors").fetchone() == (1982,)


def test_rerun_replaces_the_year(actors: psycopg.Connection) -> None:
    actors.execute("CALL load_actors(1970)")
    actors.execute("CALL load_actors(1971)")
    before = actors.execute("SELECT a::text FROM actors AS a ORDER BY 1").fetchall()
    actors.execute("UPDATE actors SET is_active = NOT is_active WHERE current_year = 1971")
    actors.execute("CALL load_actors(1971)")
    assert actors.execute("SELECT a::text FROM actors AS a ORDER BY 1").fetchall() == before


def test_a_skipped_year_is_refused(actors: psycopg.Connection) -> None:
    actors.execute("CALL load_actors(1970)")
    with pytest.raises(psycopg.errors.RaiseException, match="load year 1971 before year 1972"):
        actors.execute("CALL load_actors(1972)")


def test_a_year_without_data_is_refused(all_years: psycopg.Connection) -> None:
    with pytest.raises(psycopg.errors.RaiseException, match="no rows for year 1983"):
        all_years.execute("CALL load_actors(1983)")


def test_a_film_without_actor_id_is_refused(actors: psycopg.Connection) -> None:
    actors.execute("UPDATE actor_films SET actorid = NULL WHERE actor = 'Al Pacino'")
    with pytest.raises(psycopg.errors.NotNullViolation, match='column "actorid"'):
        actors.execute((SOLUTION / "backfill_actors.sql").read_text())


def test_an_actor_without_ratings_is_refused(actors: psycopg.Connection) -> None:
    actors.execute("UPDATE actor_films SET rating = NULL WHERE actor = 'Al Pacino' AND year = 1975")
    with pytest.raises(psycopg.errors.NotNullViolation, match='column "quality_class"'):
        actors.execute((SOLUTION / "backfill_actors.sql").read_text())


def test_an_actor_with_two_names_in_a_year_is_refused(actors: psycopg.Connection) -> None:
    """Two names make two groups, and so two rows for one actor and year."""
    actors.execute("UPDATE actor_films SET actor = 'A. Pacino' WHERE actor = 'Al Pacino' AND film = 'Serpico'")
    with pytest.raises(psycopg.errors.UniqueViolation):
        actors.execute((SOLUTION / "backfill_actors.sql").read_text())
