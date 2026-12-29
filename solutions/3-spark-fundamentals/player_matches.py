"""The join of the homework: matches, players and medals, with one row per match and player.

Usage: mise exec -- uv run python solutions/3-spark-fundamentals/player_matches.py OUT

It reads the course's files, writes the three big ones in OUT split by match, and then the result, player_matches.
"""

import sys
from pathlib import Path

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

DATA = Path(__file__).parents[2] / "intermediate-bootcamp/materials/3-spark-fundamentals/data"
BUCKETS = 16

# What one row is, and the columns that are used. Spark has no keys: read_source checks them.
KEYS = {
    "matches": ["match_id"],
    "match_details": ["match_id", "player_gamertag"],
    "medals_matches_players": ["match_id", "player_gamertag", "medal_id"],
    "medals": ["medal_id"],
    "maps": ["mapid"],
}
COLUMNS = {
    "matches": "match_id string, mapid string, playlist_id string",
    "match_details": "match_id string, player_gamertag string, player_total_kills int",
    "medals_matches_players": "match_id string, player_gamertag string, medal_id string, count int",
    "medals": "medal_id string, name string",
    "maps": "mapid string, name string",
}
# Each column on the left must exist in the table on the right: the joins would lose the row without an error.
REFERENCES = [
    ("matches", "mapid", "maps"),
    ("match_details", "match_id", "matches"),
    ("medals_matches_players", "match_id", "matches"),
    ("medals_matches_players", "medal_id", "medals"),
]


def configure(spark: SparkSession) -> None:
    # As the homework asks: Spark only copies a table to every process when the code says so.
    spark.conf.set("spark.sql.autoBroadcastJoinThreshold", "-1")
    # By default, a join by match and player moves the rows again, although they are already split by match.
    spark.conf.set("spark.sql.requireAllClusterKeysForCoPartition", "false")


def read_source(spark: SparkSession, data: Path, name: str) -> DataFrame:
    """The columns that are used, with their types. It fails without rows, with a repeated key or with a null in it."""
    text = spark.read.csv(str(data / f"{name}.csv"), header=True)
    # A cast fails with a value that is not a number. Reading with a schema would make it a null, without an error.
    # Without cache, although it is read several times: in the same session, a rerun would get the rows of the old file.
    source = text.select([F.col(c.split()[0]).cast(c.split()[1]) for c in COLUMNS[name].split(", ")])
    # count_distinct leaves out a key with a null, so the two only match without nulls and without repeated rows.
    rows, keys = source.agg(F.count("*"), F.count_distinct(*KEYS[name])).collect()[0]
    if not rows == keys > 0:
        raise ValueError(f"{name}: {rows} rows and {keys} different keys")
    # Without this, a player whose medals are not known would have a zero. It also makes a value that is not a number
    # fail here, and not when some tables are already replaced.
    numbers = [column for column, kind in source.dtypes if kind == "int"]
    unknown = rows - source.dropna(subset=numbers or KEYS[name]).count()
    if unknown > 0:
        raise ValueError(f"{name}: {unknown} rows with a null in {numbers}")
    return source


def load_sources(spark: SparkSession, data: Path, out: Path) -> dict[str, DataFrame]:
    """The five sources. The three that have matches are written in buckets: the rows of a match, in the same file."""
    sources = {name: read_source(spark, data, name) for name in KEYS}
    for name, column, other in REFERENCES:
        lost = sources[name].join(sources[other], column, "left_anti").count()
        if lost > 0:
            raise ValueError(f"{name}: {lost} rows have a {column} that is not in {other}")
    for name in ("matches", "match_details", "medals_matches_players"):
        (
            # Without repartition, each task writes its own 16 files.
            sources[name]
            .repartition(BUCKETS, "match_id")
            .write.bucketBy(BUCKETS, "match_id")
            .sortBy("match_id")
            .mode("overwrite")
            .option("path", str(out / name))
            .saveAsTable(name)
        )
        sources[name] = spark.table(name)
    return sources


def player_matches(sources: dict[str, DataFrame]) -> DataFrame:
    """One row per match and player. A match without players has no row: count matches in their own table."""
    key = KEYS["match_details"]
    # Two medals have no name: they count as medals, and not as a Killing Spree.
    is_spree = F.coalesce(F.col("name") == "Killing Spree", F.lit(False))
    # Before the join: a player has a row per medal, and each one would repeat the kills.
    medals = (
        sources["medals_matches_players"]
        .join(F.broadcast(sources["medals"]), "medal_id")
        .groupBy(key)
        .agg(F.sum("count").alias("medals"), F.sum(F.when(is_spree, F.col("count")).otherwise(0)).alias("sprees"))
    )
    # FULL, because each side has players that the other does not. Without medals, there were none: a zero. Without
    # match_details, the kills are not known: a null.
    # Spark does not know that the result is still split by match, and moves it once more. The big tables do not move.
    players = sources["match_details"].join(medals, key, "full")
    maps = sources["maps"].withColumnRenamed("name", "map")
    return (
        players.join(sources["matches"], "match_id")
        .join(F.broadcast(maps), "mapid")
        .select(
            *key,
            "playlist_id",
            "mapid",
            "map",
            F.col("player_total_kills").alias("kills"),
            F.coalesce("medals", F.lit(0)).alias("medals"),
            F.coalesce("sprees", F.lit(0)).alias("killing_sprees"),
        )
    )


def main(out: Path, data: Path = DATA) -> None:
    spark = SparkSession.builder.config("spark.sql.warehouse.dir", str(out)).getOrCreate()
    configure(spark)
    result = player_matches(load_sources(spark, data, out))
    result.write.mode("overwrite").parquet(str(out / "player_matches"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: player_matches.py OUT")
    main(Path(sys.argv[1]).resolve())
