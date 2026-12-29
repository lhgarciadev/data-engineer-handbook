import re
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession
from pyspark.testing import assertDataFrameEqual
from sizes import ORDERS, main, size


@pytest.fixture
def players(spark: SparkSession) -> DataFrame:
    # 500 matches with 8 players. The players repeat in other matches, and there are few playlists and maps.
    return spark.range(4000).selectExpr(
        "md5(string(id div 8)) match_id",
        "md5(string(id % 700)) player_gamertag",
        "md5(string(hash(id div 8) % 5)) playlist_id",
        "md5(string(hash(id div 8, 1) % 7)) mapid",
        "int(id % 30) kills",
        "int(id % 11) medals",
        "int(id % 3) killing_sprees",
    )


def test_only_the_order_changes(spark: SparkSession, players: DataFrame, tmp_path: Path) -> None:
    # By kills, because it separates the rows of a match: sort would put them in different files.
    total = size(players, 4, "kills, match_id", tmp_path / "sizes")
    files = sorted((tmp_path / "sizes").glob("*.parquet"))
    tables = [spark.read.parquet(str(file)) for file in files]
    assert len(files) == 4
    assert total == sum(file.stat().st_size for file in files)
    assert sum(table.select("match_id").distinct().count() for table in tables) == 500  # each match, in one file
    first = [(row.kills, row.match_id) for row in tables[0].collect()]
    assert first == sorted(first)
    assertDataFrameEqual(spark.read.parquet(str(tmp_path / "sizes")), players)


def test_main_measures_every_order_and_leaves_the_table_as_it_was(
    players: DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    players.write.parquet(str(tmp_path / "player_matches"))
    before = sorted(tmp_path.rglob("*"))
    main(tmp_path)
    lines = capsys.readouterr().out.splitlines()
    rows = [re.fullmatch(r"files: +(\d+), order: (.+?) +([\d,]+) KB", line) for line in lines]
    kilobytes = {(int(row[1]), row[2]): int(row[3].replace(",", "")) for row in rows if row}
    assert kilobytes.keys() == {(files, order) for files in (16, 1) for order in ORDERS}
    assert kilobytes[1, "mapid, playlist_id, match_id"] < kilobytes[1, "rand(1)"]
    assert sorted(tmp_path.rglob("*")) == before
