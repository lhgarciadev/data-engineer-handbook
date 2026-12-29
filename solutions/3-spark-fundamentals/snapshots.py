"""What Postgres did for the tables of modules 1 and 2 and Spark does not: refuse wrong rows and replace a snapshot."""

from pathlib import Path

from pyspark.sql import DataFrame
from pyspark.sql import functions as F


def check_constraints(table: DataFrame, name: str, key: list[str]) -> None:
    """The primary key, and NOT NULL in every column. It needs rows: without them, the old snapshot would stay."""
    rows, keys = table.agg(F.count("*"), F.count_distinct(*key)).collect()[0]
    complete = table.dropna().count()
    if not rows == keys == complete > 0:
        raise ValueError(f"{name}: {rows} rows, {keys} different keys and {complete} rows without nulls")


def replace_snapshot(table: DataFrame, out: Path, column: str) -> None:
    """The DELETE and INSERT. Without dynamic, overwrite would also delete the other snapshots."""
    writer = table.write.mode("overwrite").option("partitionOverwriteMode", "dynamic")
    writer.partitionBy(column).parquet(str(out))
