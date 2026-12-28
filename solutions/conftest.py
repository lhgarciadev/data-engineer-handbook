from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.pq import TransactionStatus

OPEN = (TransactionStatus.INTRANS, TransactionStatus.INERROR)
COURSE = Path(__file__).parents[1] / "intermediate-bootcamp/materials/1-dimensional-data-modeling"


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
def load_once(
    request: pytest.FixtureRequest, loaded: dict[tuple[str, ...], psycopg.Connection]
) -> Iterator[Callable[..., psycopg.Connection]]:
    """Run some steps, SQL or files of the test's own module, only the first time that a test asks for them.

    Each test starts from the result of those steps: what it changes in the tables is undone when it ends. Sequences
    and the settings of the connection are not: a test must not depend on them, nor end the transaction.
    """
    solution = request.path.parents[1]
    used: set[tuple[str, ...]] = set()
    with ExitStack() as undo:

        def load(*names: str) -> psycopg.Connection:
            # With its folder: two modules can have a file with the same name.
            steps = tuple(str(solution / name) if name.endswith(".sql") else name for name in names)
            if steps not in loaded:
                connection = connect()
                try:
                    for step in steps:
                        connection.execute(Path(step).read_text() if step.endswith(".sql") else step)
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
