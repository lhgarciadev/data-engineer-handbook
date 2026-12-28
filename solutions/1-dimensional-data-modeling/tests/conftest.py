from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.pq import TransactionStatus

OPEN = (TransactionStatus.INTRANS, TransactionStatus.INERROR)
SOLUTION = Path(__file__).parents[1]
COURSE = Path(__file__).parents[3] / "intermediate-bootcamp/materials/1-dimensional-data-modeling"


def course_settings() -> dict[str, str]:
    """The .env that the course's docker compose uses. `make db` creates it."""
    lines = (COURSE / ".env").read_text().splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and not line.startswith("#"))


def connect() -> psycopg.Connection:
    """A connection whose new types and tables go to a schema of its own, which is never committed.

    The course tables stay readable in public. The SQL under test must not commit.
    """
    settings = course_settings()
    connection = psycopg.connect(
        host="localhost",
        port=settings["HOST_PORT"],
        dbname=settings["POSTGRES_SCHEMA"],  # the course's compose file names the database with this one
        user=settings["POSTGRES_USER"],
        password=settings["POSTGRES_PASSWORD"],
        connect_timeout=5,
    )
    schema = f"pair_test_{uuid4().hex}"  # two open connections cannot create the same one
    connection.execute(f"CREATE SCHEMA {schema}")
    connection.execute(f"SET LOCAL search_path = {schema}, public")
    return connection


@pytest.fixture(scope="session")
def loaded() -> Iterator[dict[tuple[str, ...], psycopg.Connection]]:
    """The connections of load_once. Closing them undoes everything."""
    connections: dict[tuple[str, ...], psycopg.Connection] = {}
    yield connections
    for connection in connections.values():
        connection.close()


@pytest.fixture
def load_once(loaded: dict[tuple[str, ...], psycopg.Connection]) -> Iterator[Callable[..., psycopg.Connection]]:
    """Run some steps, files of the solution or SQL, only the first time that a test asks for them.

    Each test starts from the result of those steps: what it changes in the tables is undone when it ends. Sequences
    and the settings of the connection are not: a test must not depend on them, nor end the transaction.
    """
    used: set[tuple[str, ...]] = set()
    with ExitStack() as undo:

        def load(*steps: str) -> psycopg.Connection:
            if steps not in loaded:
                connection = connect()
                try:
                    for step in steps:
                        connection.execute((SOLUTION / step).read_text() if step.endswith(".sql") else step)
                except psycopg.Error:
                    connection.close()
                    raise
                loaded[steps] = connection
            connection = loaded[steps]
            used.add(steps)
            undo.enter_context(connection.transaction(force_rollback=True))
            # A procedure that ran before remembers the course table, and would not see a copy that hides it.
            connection.execute("DISCARD PLANS")
            return connection

        yield load

        # Without this, the tests after it would fail, and not the one that did it.
        if any(loaded[steps].info.transaction_status not in OPEN for steps in used):
            undo.pop_all()
            for steps in used:
                loaded.pop(steps).close()
            pytest.fail("the test ended the transaction of load_once")


@pytest.fixture
def db(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The course tables, and nothing else."""
    return load_once()


FILMS = "CREATE TABLE actor_films AS SELECT * FROM public.actor_films WHERE year <= 1982"


@pytest.fixture
def players(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table and its load."""
    return load_once("players.sql", "load_players.sql")


@pytest.fixture
def all_seasons(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    return load_once("players.sql", "load_players.sql", "backfill_players.sql")


@pytest.fixture
def actors(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table, its load, and a copy of the films that hides the course table."""
    return load_once(FILMS, "actors.sql", "load_actors.sql")


@pytest.fixture
def all_years(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    return load_once(FILMS, "actors.sql", "load_actors.sql", "backfill_actors.sql")
