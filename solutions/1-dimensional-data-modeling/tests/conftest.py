from collections.abc import Callable

import psycopg
import pytest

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
