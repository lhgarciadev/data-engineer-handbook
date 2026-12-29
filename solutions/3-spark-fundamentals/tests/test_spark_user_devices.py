from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession
from pyspark.testing import assertDataFrameEqual
from user_devices_cumulated import SCHEMA, main, user_devices_cumulated

EVENTS = "user_id decimal(20,0), device_id decimal(20,0), event_time string"
DEVICES = "device_id decimal(20,0), browser_type string"
ANN, BOB = Decimal("18435383346457000000"), Decimal("18435383346457000001")  # only the last digit changes
CHROME, SAFARI, LOST = Decimal(1), Decimal(2), Decimal(3)
JAN_1, JAN_2, JAN_3 = date(2023, 1, 1), date(2023, 1, 2), date(2023, 1, 3)


@pytest.fixture
def events(spark: SparkSession) -> DataFrame:
    rows = [
        (ANN, CHROME, "2023-01-01 00:00:00.000000"),
        (ANN, CHROME, "2023-01-01 23:59:59.999000"),  # twice on the same day
        (ANN, SAFARI, "2023-01-02 10:00:00.000000"),
        (BOB, None, "2023-01-02 10:00:00.000000"),
        (None, CHROME, "2023-01-02 10:00:00.000000"),  # it cannot be given to anyone
        (ANN, CHROME, "2023-01-03 10:00:00.000000"),
    ]
    return spark.createDataFrame(rows, EVENTS)


@pytest.fixture
def devices(spark: SparkSession) -> DataFrame:
    # The source repeats every row.
    return spark.createDataFrame([(CHROME, "Chrome"), (CHROME, "Chrome"), (SAFARI, "Safari")], DEVICES)


def test_each_day_adds_to_the_day_before_and_a_rerun_replaces_only_its_snapshot(
    spark: SparkSession, events: DataFrame, devices: DataFrame, tmp_path: Path
) -> None:
    events.write.parquet(str(tmp_path / "events"))
    devices.write.parquet(str(tmp_path / "devices"))
    table = tmp_path / "user_devices_cumulated"
    table.mkdir()  # what a first load that fails leaves
    for day in (JAN_1, JAN_2, JAN_3):
        main(tmp_path, tmp_path, day)
    # The first snapshot and the last one have now a wrong row.
    wrong = spark.createDataFrame([(BOB, "Opera", [JAN_3])], SCHEMA.removesuffix(", snapshot_date date"))
    for day in (JAN_1, JAN_3):
        wrong.write.mode("append").parquet(str(table / f"snapshot_date={day}"))
        main(tmp_path, tmp_path, day)
    expected = [
        (ANN, "Chrome", [JAN_1], JAN_1),
        (ANN, "Chrome", [JAN_1], JAN_2),
        (ANN, "Safari", [JAN_2], JAN_2),
        (BOB, "unknown", [JAN_2], JAN_2),
        (ANN, "Chrome", [JAN_1, JAN_3], JAN_3),
        (ANN, "Safari", [JAN_2], JAN_3),
        (BOB, "unknown", [JAN_2], JAN_3),
    ]
    # Exact: by default, it takes as equal two ids that differ in the last digits.
    assertDataFrameEqual(spark.read.parquet(str(table)), spark.createDataFrame(expected, SCHEMA), rtol=0, atol=0)


def test_a_day_without_the_one_before_fails(spark: SparkSession, events: DataFrame, devices: DataFrame) -> None:
    nothing = spark.createDataFrame([], SCHEMA)
    with pytest.raises(ValueError, match="load the day before 2023-01-02 first"):
        user_devices_cumulated(spark, nothing, events, devices, JAN_2)
    # The past can be only in the table.
    old = spark.createDataFrame([(ANN, "Chrome", [JAN_1], JAN_1)], SCHEMA)
    with pytest.raises(ValueError, match="load the day before 2023-01-03 first"):
        user_devices_cumulated(spark, old, events.filter("event_time >= '2023-01-03'"), devices, JAN_3)


def test_a_day_without_events_fails_except_the_known_one(
    spark: SparkSession, events: DataFrame, devices: DataFrame
) -> None:
    def day_before(day: date) -> DataFrame:
        return spark.createDataFrame([(ANN, "Chrome", [JAN_1], day)], SCHEMA)

    with pytest.raises(ValueError, match="events has no rows for 2023-01-04"):
        user_devices_cumulated(spark, day_before(JAN_3), events, devices, date(2023, 1, 4))
    known = user_devices_cumulated(spark, day_before(date(2023, 1, 19)), events, devices, date(2023, 1, 20))
    assertDataFrameEqual(known, day_before(date(2023, 1, 20)))
    # If its events arrive some day, they count.
    late = spark.createDataFrame([(ANN, CHROME, "2023-01-20 10:00:00.000000")], EVENTS)
    known = user_devices_cumulated(spark, day_before(date(2023, 1, 19)), late, devices, date(2023, 1, 20))
    expected = [(ANN, "Chrome", [JAN_1, date(2023, 1, 20)], date(2023, 1, 20))]
    assertDataFrameEqual(known, spark.createDataFrame(expected, SCHEMA))


def test_a_snapshot_without_rows_fails(spark: SparkSession, events: DataFrame, devices: DataFrame) -> None:
    with pytest.raises(ValueError, match="user_devices_cumulated: 0 rows"):
        user_devices_cumulated(
            spark, spark.createDataFrame([], SCHEMA), events.filter("user_id IS NULL"), devices, JAN_2
        )


def test_a_device_that_is_not_in_devices_fails(spark: SparkSession, events: DataFrame, devices: DataFrame) -> None:
    lost = events.union(spark.createDataFrame([(BOB, LOST, "2023-01-01 10:00:00.000000")], EVENTS))
    with pytest.raises(ValueError, match="2 rows, 1 different keys and 1 rows without nulls"):
        user_devices_cumulated(spark, spark.createDataFrame([], SCHEMA), lost, devices, JAN_1)
