from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest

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
