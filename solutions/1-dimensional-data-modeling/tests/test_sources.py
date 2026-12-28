"""The course data that the module starts from."""

import psycopg
import pytest


@pytest.mark.parametrize(
    ("table", "key", "rows"),
    [
        ("player_seasons", "player_name, season", 12_869),
        ("actor_films", "actorid, filmid", 169_770),
    ],
)
def test_source_is_complete_and_unique(db: psycopg.Connection, table: str, key: str, rows: int) -> None:
    query = f"SELECT count(*), count(DISTINCT ({key})) FROM public.{table}"
    assert db.execute(query).fetchone() == (rows, rows)


@pytest.mark.parametrize(
    ("table", "columns"),
    [("player_seasons", "draft_year, college, pts"), ("actor_films", "actor, year, rating")],
)
def test_source_has_the_values_the_loads_need(db: psycopg.Connection, table: str, columns: str) -> None:
    """The loads refuse most nulls, but a film without year would be left out and avg() skips a null rating."""
    query = f"SELECT count(*) FROM public.{table} WHERE num_nulls({columns}) > 0"
    assert db.execute(query).fetchone() == (0,)


def test_new_tables_stay_out_of_the_course_schema(db: psycopg.Connection) -> None:
    db.execute("CREATE TABLE players (player_name TEXT)")
    schema = db.execute(
        "SELECT relnamespace::regnamespace::text FROM pg_class WHERE oid = 'players'::regclass"
    ).fetchone()
    assert schema is not None and schema[0].startswith("pair_test_")
