from collections.abc import Callable

import psycopg
import pytest

SOURCES = (
    "CREATE TABLE events AS SELECT * FROM public.events",
    "CREATE TABLE devices AS SELECT * FROM public.devices",
)


@pytest.fixture
def empty(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The empty table of active days and its load, on copies that hide the course tables."""
    return load_once(*SOURCES, "user_devices_cumulated.sql", "load_user_devices_cumulated.sql")


@pytest.fixture
def january(load_once: Callable[..., psycopg.Connection]) -> psycopg.Connection:
    """The active days of all the events, with their view as bits."""
    return load_once(
        *SOURCES,
        "user_devices_cumulated.sql",
        "load_user_devices_cumulated.sql",
        "backfill_user_devices_cumulated.sql",
        "user_devices_datelist_int.sql",
    )
