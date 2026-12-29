"""The jobs of Spark give the same rows as the SQL of modules 1 and 2, with the data of the course."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

import actors_history_scd
import psycopg
import pytest
import user_devices_cumulated
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql.types import StructType
from pyspark.testing import assertDataFrameEqual

ACTORS = "actorid string, actor string, quality_class string, is_active boolean, current_year int"
MODULE_1, MODULE_2 = "../1-dimensional-data-modeling", "../2-fact-data-modeling"
FILMS = "CREATE TABLE actor_films AS SELECT * FROM public.actor_films WHERE year <= 1982"


def from_postgres(spark: SparkSession, db: psycopg.Connection, query: str, schema: str | StructType) -> DataFrame:
    return spark.createDataFrame(db.execute(query).fetchall(), schema)


def test_actors_history(spark: SparkSession, load_once: Callable[..., psycopg.Connection], tmp_path: Path) -> None:
    files = (
        "actors.sql",
        "load_actors.sql",
        "backfill_actors.sql",
        "actors_history_scd.sql",
        "load_actors_history_scd.sql",
    )
    db = load_once(FILMS, *(f"{MODULE_1}/{file}" for file in files), "CALL load_actors_history_scd(1982)")
    actors = "SELECT actorid, actor, quality_class::text, is_active, current_year FROM actors"
    from_postgres(spark, db, actors, ACTORS).write.parquet(str(tmp_path / "actors"))
    actors_history_scd.main(tmp_path, tmp_path, 1982)
    history = """
        SELECT actorid, actor, quality_class::text, is_active, start_date, end_date, current_year
        FROM actors_history_scd
    """
    result = spark.read.parquet(str(tmp_path / "actors_history_scd"))
    assertDataFrameEqual(result, from_postgres(spark, db, history, result.schema))


# The first day, the one without events, and the last one.
@pytest.mark.parametrize("day", [date(2023, 1, 1), date(2023, 1, 20), date(2023, 1, 31)], ids=str)
def test_user_devices(
    spark: SparkSession, load_once: Callable[..., psycopg.Connection], tmp_path: Path, day: date
) -> None:
    files = ("user_devices_cumulated.sql", "load_user_devices_cumulated.sql", "backfill_user_devices_cumulated.sql")
    db = load_once(*(f"{MODULE_2}/{file}" for file in files))
    table = str(tmp_path / "user_devices_cumulated")
    events = from_postgres(
        spark,
        db,
        "SELECT user_id, device_id, event_time FROM events",
        "user_id decimal(20,0), device_id decimal(20,0), event_time string",
    )
    events.write.parquet(str(tmp_path / "events"))
    devices = from_postgres(
        spark, db, "SELECT device_id, browser_type FROM devices", "device_id decimal(20,0), browser_type string"
    )
    devices.write.parquet(str(tmp_path / "devices"))
    snapshot = "SELECT * FROM user_devices_cumulated WHERE snapshot_date"
    before = from_postgres(spark, db, f"{snapshot} = '{day}'::date - 1", user_devices_cumulated.SCHEMA)
    if not before.isEmpty():
        before.write.partitionBy("snapshot_date").parquet(table)
    user_devices_cumulated.main(tmp_path, tmp_path, day)
    result = spark.read.parquet(table).filter(f"snapshot_date = '{day}'")
    expected = from_postgres(spark, db, f"{snapshot} = '{day}'", user_devices_cumulated.SCHEMA)
    # Exact: by default, it takes as equal two ids that differ in the last digits.
    assertDataFrameEqual(result, expected, rtol=0, atol=0)
