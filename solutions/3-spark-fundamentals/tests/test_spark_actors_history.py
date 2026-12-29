from pathlib import Path

import pytest
from actors_history_scd import actors_history_scd, main
from pyspark.sql import DataFrame, SparkSession
from pyspark.testing import assertDataFrameEqual

ACTORS = "actorid string, actor string, quality_class string, is_active boolean, current_year int"
PERIODS = "actorid string, actor string, quality_class string, is_active boolean, start_date int, end_date int"
HISTORY = f"{PERIODS}, current_year int"


@pytest.fixture
def actors(spark: SparkSession) -> DataFrame:
    rows = [
        # Good again after a year as star: it is a new period, and not the first one.
        ("1", "Ann", "good", True, 2000),
        ("1", "Ann", "good", True, 2001),
        ("1", "Ann", "star", True, 2002),
        ("1", "Ann", "good", True, 2003),
        # Only is_active changes, and it goes back. It has the same name as another actor.
        ("2", "Ann", "bad", True, 2001),
        ("2", "Ann", "bad", False, 2002),
        ("2", "Ann", "bad", True, 2003),
    ]
    return spark.createDataFrame(rows, ACTORS)


def test_each_period_without_changes_is_one_row(spark: SparkSession, actors: DataFrame) -> None:
    expected = [
        ("1", "Ann", "good", True, 2000, 2001, 2003),
        ("1", "Ann", "star", True, 2002, 2002, 2003),
        ("1", "Ann", "good", True, 2003, 2003, 2003),
        ("2", "Ann", "bad", True, 2001, 2001, 2003),
        ("2", "Ann", "bad", False, 2002, 2002, 2003),
        ("2", "Ann", "bad", True, 2003, 2003, 2003),
    ]
    assertDataFrameEqual(actors_history_scd(spark, actors, 2003), spark.createDataFrame(expected, HISTORY))


def test_a_rerun_replaces_only_its_snapshot(spark: SparkSession, actors: DataFrame, tmp_path: Path) -> None:
    actors.write.parquet(str(tmp_path / "actors"))
    main(tmp_path, tmp_path, 2000)
    main(tmp_path, tmp_path, 2001)
    # The snapshot of 2001 has now a wrong row, and 2000 stays as it is.
    wrong = spark.createDataFrame([("9", "Nobody", "bad", True, 2001, 2001)], PERIODS)
    wrong.write.mode("append").parquet(str(tmp_path / "actors_history_scd/current_year=2001"))
    main(tmp_path, tmp_path, 2001)
    expected = [
        ("1", "Ann", "good", True, 2000, 2000, 2000),
        ("1", "Ann", "good", True, 2000, 2001, 2001),
        ("2", "Ann", "bad", True, 2001, 2001, 2001),
    ]
    loaded = spark.read.parquet(str(tmp_path / "actors_history_scd"))
    assertDataFrameEqual(loaded, spark.createDataFrame(expected, HISTORY))


def test_a_year_without_rows_fails(spark: SparkSession, actors: DataFrame) -> None:
    with pytest.raises(ValueError, match="actors has no rows for year 2004"):
        actors_history_scd(spark, actors, 2004)


@pytest.mark.parametrize(
    ("actorid", "quality_class", "message"),
    [
        ("1", "bad", "8 rows, 7 different keys and 8 rows without nulls"),
        (None, "bad", "8 rows, 7 different keys and 7 rows without nulls"),
        ("3", None, "8 rows, 8 different keys and 7 rows without nulls"),
        ("3", "Good", "actors has a quality_class that is not in"),
    ],
    ids=["repeated key", "null key", "null class", "unknown class"],
)
def test_what_postgres_refused_fails(
    spark: SparkSession, actors: DataFrame, actorid: str | None, quality_class: str | None, message: str
) -> None:
    wrong = actors.union(spark.createDataFrame([(actorid, "Ann", quality_class, True, 2003)], ACTORS))
    with pytest.raises(ValueError, match=message):
        actors_history_scd(spark, wrong, 2003)
