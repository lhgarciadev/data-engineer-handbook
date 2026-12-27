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


def test_new_tables_stay_out_of_the_course_schema(db: psycopg.Connection) -> None:
    db.execute("CREATE TABLE players (player_name TEXT)")
    row = db.execute("SELECT 'players'::regclass::oid = to_regclass('pair_test.players')::oid").fetchone()
    assert row == (True,)
