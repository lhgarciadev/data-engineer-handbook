"""load_user_devices_cumulated.sql of module 2, in Spark: the active days of each user, from the snapshot before.

Usage: mise exec -- uv run python solutions/3-spark-fundamentals/user_devices_cumulated.py SOURCE OUT DAY

SOURCE has the tables events and devices as Parquet, and OUT gets user_devices_cumulated, with a folder per snapshot.
Grain: one row per user, browser and snapshot, from the first day that the user was seen with that browser.
It loads one day. After loading an old one again, load the later ones too, in order: in Postgres, the load did it.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from snapshots import check_constraints, replace_snapshot

# The ids go up to 2^64, which does not fit in a BIGINT.
SCHEMA = "user_id decimal(20,0), browser_type string, device_activity_datelist array<date>, snapshot_date date"
# Nothing was recorded on this day, and it will not arrive.
KNOWN_EMPTY = date(2023, 1, 20)

# The query of Postgres. Only the lists are written in another way.
QUERY = """
WITH today AS (
    SELECT DISTINCT
        e.user_id,
        -- Not COALESCE: a device that is not in devices gives a null, and check_constraints refuses it.
        CASE WHEN e.device_id IS NULL THEN 'unknown' ELSE d.browser_type END AS browser_type
    FROM {events} AS e
    LEFT JOIN {devices} AS d ON e.device_id = d.device_id
    WHERE CAST(e.event_time AS DATE) = :day AND e.user_id IS NOT NULL
)

SELECT
    COALESCE(y.user_id, t.user_id) AS user_id,
    COALESCE(y.browser_type, t.browser_type) AS browser_type,
    COALESCE(y.device_activity_datelist, CAST(ARRAY() AS ARRAY<DATE>))
    || CASE WHEN t.user_id IS NULL THEN CAST(ARRAY() AS ARRAY<DATE>) ELSE ARRAY(:day) END AS device_activity_datelist,
    :day AS snapshot_date
FROM {yesterday} AS y
FULL OUTER JOIN today AS t ON y.user_id = t.user_id AND y.browser_type = t.browser_type
"""


def user_devices_cumulated(
    spark: SparkSession, loaded: DataFrame, events: DataFrame, devices: DataFrame, day: date
) -> DataFrame:
    """The snapshot of a day. loaded has the snapshots that exist."""
    event_day = F.to_date("event_time")
    yesterday = loaded.filter(F.col("snapshot_date") == day - timedelta(days=1))
    # Without this, a skipped day would restart every history. Only the first day has nothing before it.
    if yesterday.isEmpty() and not (
        loaded.filter(F.col("snapshot_date") < day).isEmpty() and events.filter(event_day < day).isEmpty()
    ):
        raise ValueError(f"load the day before {day} first")
    # Without this, a day that has not arrived would leave everyone without activity.
    if day != KNOWN_EMPTY and events.filter(event_day == day).isEmpty():
        raise ValueError(f"events has no rows for {day}")
    snapshot = spark.sql(QUERY, args={"day": day}, yesterday=yesterday, events=events, devices=devices)
    check_constraints(snapshot, "user_devices_cumulated", ["user_id", "browser_type"])
    return snapshot


def main(source: Path, out: Path, day: date) -> None:
    spark = SparkSession.builder.getOrCreate()
    events, devices = (spark.read.parquet(str(source / name)) for name in ("events", "devices"))
    table = out / "user_devices_cumulated"
    # With its schema, because a first load that fails leaves the folder empty, and the rerun could not read it.
    loaded = spark.read.schema(SCHEMA).parquet(str(table)) if table.exists() else spark.createDataFrame([], SCHEMA)
    replace_snapshot(user_devices_cumulated(spark, loaded, events, devices, day), table, "snapshot_date")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: user_devices_cumulated.py SOURCE OUT DAY")
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), date.fromisoformat(sys.argv[3]))
