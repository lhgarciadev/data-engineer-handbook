"""load_actors_history_scd.sql of module 1, in Spark: one snapshot of the history of each actor.

Usage: mise exec -- uv run python solutions/3-spark-fundamentals/actors_history_scd.py SOURCE OUT YEAR

SOURCE has the table actors as Parquet, and OUT gets actors_history_scd, with a folder per snapshot.
Grain: one row per actor, period with the same quality_class and is_active, and snapshot.
"""

import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from snapshots import check_constraints, replace_snapshot

# In Postgres, the type of the column refuses any other.
CLASSES = ["bad", "average", "good", "star"]

# The same steps as in Postgres: mark the years that change, count the changes so far, and make a row of each period.
QUERY = """
WITH changes AS (
    SELECT
        actorid,
        actor,
        quality_class,
        is_active,
        current_year,
        quality_class IS DISTINCT FROM LAG(quality_class) OVER by_year
        OR is_active IS DISTINCT FROM LAG(is_active) OVER by_year AS did_change
    FROM {actors}
    WHERE current_year <= :year
    WINDOW by_year AS (PARTITION BY actorid ORDER BY current_year)
),

periods AS (
    SELECT
        *,
        COUNT(*) FILTER (WHERE did_change) OVER (PARTITION BY actorid ORDER BY current_year) AS period
    FROM changes
)

SELECT
    actorid,
    actor,
    quality_class,
    is_active,
    MIN(current_year) AS start_date,
    MAX(current_year) AS end_date,
    :year AS current_year
FROM periods
GROUP BY actorid, actor, quality_class, is_active, period
"""


def actors_history_scd(spark: SparkSession, actors: DataFrame, year: int) -> DataFrame:
    if actors.filter(F.col("current_year") == year).isEmpty():
        raise ValueError(f"actors has no rows for year {year}")
    used = actors.select("actorid", "actor", "quality_class", "is_active", "current_year")
    check_constraints(used, "actors", ["actorid", "current_year"])
    if not used.filter(~F.col("quality_class").isin(CLASSES)).isEmpty():
        raise ValueError(f"actors has a quality_class that is not in {CLASSES}")
    return spark.sql(QUERY, args={"year": year}, actors=used)


def main(source: Path, out: Path, year: int) -> None:
    spark = SparkSession.builder.getOrCreate()
    history = actors_history_scd(spark, spark.read.parquet(str(source / "actors")), year)
    replace_snapshot(history, out / "actors_history_scd", "current_year")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: actors_history_scd.py SOURCE OUT YEAR")
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]))
