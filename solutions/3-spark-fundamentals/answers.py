"""The four questions of the homework, each one counted where its rows are not repeated or lost.

Usage: mise exec -- uv run python solutions/3-spark-fundamentals/answers.py OUT

OUT is the folder of player_matches.py, from a run that finished: after a failed one, it can mix old and new tables.
It prints the first three places, and more if there is a tie.
"""

import sys
from pathlib import Path

from player_matches import DATA, read_source
from pyspark.sql import DataFrame, SparkSession, Window
from pyspark.sql import functions as F

# Of the 69,420 players, 50,229 have one game, and one very good game would win. The winner changes with this number:
# the README says how.
MIN_GAMES = 30


def kills_per_game(players: DataFrame, min_games: int) -> DataFrame:
    """One row per player with enough games. A game whose kills are not known does not count, not even in games."""
    return (
        players.groupBy("player_gamertag")
        .agg(F.avg("kills").alias("kills_per_game"), F.count("kills").alias("games"))
        .filter(F.col("games") >= min_games)
    )


def most_played(matches: DataFrame, column: str) -> DataFrame:
    """One row per playlist or map. From matches, because the join loses the ones without players."""
    return matches.groupBy(column).agg(F.count("*").alias("matches"))


def sprees_by_map(players: DataFrame) -> DataFrame:
    """One row per map. The total favors the map that is played most, so it also has the medals per player and match."""
    return players.groupBy("mapid").agg(
        F.sum("killing_sprees").alias("killing_sprees"), F.avg("killing_sprees").alias("sprees_per_player")
    )


def top(table: DataFrame, metric: str) -> DataFrame:
    """The first three places. With a tie, all of the tied: a limit would leave some of them out, by chance."""
    place = F.rank().over(Window.orderBy(F.desc(metric)))
    return table.withColumn("place", place).filter("place <= 3").orderBy("place")


def answers(players: DataFrame, matches: DataFrame, maps: DataFrame) -> dict[str, DataFrame]:
    # By mapid, and the name later: some maps have no name, and by name they would be only one.
    sprees = sprees_by_map(players).join(maps, "mapid", "left")
    return {
        "Most kills per game": top(kills_per_game(players, min_games=1), "kills_per_game"),
        f"Most kills per game, with {MIN_GAMES} games or more": top(
            kills_per_game(players, MIN_GAMES), "kills_per_game"
        ),
        "Most played playlist": top(most_played(matches, "playlist_id"), "matches"),
        "Most played map": top(most_played(matches, "mapid").join(maps, "mapid", "left"), "matches"),
        "Map with the most Killing Spree medals": top(sprees, "killing_sprees"),
        "Map with the most Killing Spree medals per player and match": top(sprees, "sprees_per_player"),
    }


def main(out: Path, data: Path = DATA) -> None:
    spark = SparkSession.builder.getOrCreate()
    players, matches = (spark.read.parquet(str(out / name)) for name in ("player_matches", "matches"))
    for question, answer in answers(players, matches, read_source(spark, data, "maps")).items():
        print(question)
        answer.show(truncate=False)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: answers.py OUT")
    main(Path(sys.argv[1]).resolve())
