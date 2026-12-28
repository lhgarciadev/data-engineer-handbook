from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

SOLUTION = Path(__file__).parents[1]
COURSE = Path(__file__).parents[3] / "intermediate-bootcamp/materials/1-dimensional-data-modeling"


def course_settings() -> dict[str, str]:
    """The .env that the course's docker compose uses. `make db` creates it."""
    lines = (COURSE / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


@pytest.fixture
def db() -> Iterator[psycopg.Connection]:
    """A connection whose new types and tables go to a temporary schema, undone at the end.

    The course tables stay readable in public. The SQL under test must not commit.
    """
    settings = course_settings()
    with psycopg.connect(
        host="localhost",
        port=settings["HOST_PORT"],
        dbname=settings["POSTGRES_SCHEMA"],  # the course's compose file names the database with this one
        user=settings["POSTGRES_USER"],
        password=settings["POSTGRES_PASSWORD"],
        connect_timeout=5,
    ) as connection:
        connection.execute("CREATE SCHEMA pair_test")
        connection.execute("SET LOCAL search_path = pair_test, public")
        yield connection
        connection.rollback()


@pytest.fixture
def players(db: psycopg.Connection) -> psycopg.Connection:
    """The empty table and its load."""
    for name in ("players.sql", "load_players.sql"):
        db.execute((SOLUTION / name).read_text())
    return db


@pytest.fixture
def all_seasons(players: psycopg.Connection) -> psycopg.Connection:
    players.execute((SOLUTION / "backfill_players.sql").read_text())
    return players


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
