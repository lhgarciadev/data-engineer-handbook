"""The size on disk of player_matches with several orders of its rows.

Usage: mise exec -- uv run python solutions/3-spark-fundamentals/sizes.py OUT

OUT is the folder of player_matches.py. The files to measure go in a temporary folder, and OUT does not change.
"""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from player_matches import BUCKETS
from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F

ORDERS = [
    "rand(1)",  # no order
    "match_id",  # how player_matches.py leaves them, because of its joins
    "player_gamertag",
    "playlist_id, mapid, match_id",
    "mapid, playlist_id, match_id",
    "mapid, playlist_id, player_gamertag",
    "mapid, playlist_id, killing_sprees, kills, medals",  # from few different values to many
]


def size(players: DataFrame, files: int, order: str, folder: Path) -> int:
    """The bytes of the table. Each file has the same rows with every order, so only the order changes the size."""
    columns = [F.expr(column) for column in order.split(", ")]
    # sort would order the whole table: it moves the rows to other files, and more than the order would change.
    players.repartition(files, "match_id").sortWithinPartitions(*columns).write.parquet(str(folder))
    return sum(file.stat().st_size for file in folder.glob("*.parquet"))


def main(out: Path) -> None:
    players = SparkSession.builder.getOrCreate().read.parquet(str(out / "player_matches"))
    with TemporaryDirectory() as folder:
        for files in (BUCKETS, 1):
            for number, order in enumerate(ORDERS):
                kilobytes = size(players, files, order, Path(folder) / f"{files}-{number}") / 1000
                print(f"files: {files:2}, order: {order:50} {kilobytes:6,.0f} KB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: sizes.py OUT")
    main(Path(sys.argv[1]).resolve())
