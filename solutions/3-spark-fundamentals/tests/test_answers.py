from pathlib import Path

import pytest
from answers import MIN_GAMES, answers, kills_per_game, main, most_played, sprees_by_map, top
from pyspark.sql import DataFrame, SparkSession
from pyspark.testing import assertDataFrameEqual

PLAYERS = "match_id string, player_gamertag string, mapid string, kills int, killing_sprees bigint"


@pytest.fixture
def players(spark: SparkSession) -> DataFrame:
    rows = [
        ("m1", "ann", "arena", 10, 2),
        ("m1", "bob", "arena", 30, 1),  # one very good game
        ("m2", "ann", "arena", 20, 1),
        ("m3", "ann", "raid", None, 3),  # medals, and unknown kills
        ("m3", "cid", "raid", None, 0),
    ]
    return spark.createDataFrame(rows, PLAYERS)


@pytest.fixture
def matches(spark: SparkSession) -> DataFrame:
    # Nobody played m4 nor m5, and with them raid is the most played.
    rows = [("m1", "arena", "a"), ("m2", "arena", "a"), ("m3", "raid", "b"), ("m4", "raid", "b"), ("m5", "raid", "b")]
    return spark.createDataFrame(rows, "match_id string, mapid string, playlist_id string")


def test_unknown_kills_are_not_a_game(spark: SparkSession, players: DataFrame) -> None:
    schema = "player_gamertag string, kills_per_game double, games bigint"
    assertDataFrameEqual(
        kills_per_game(players, min_games=1), spark.createDataFrame([("ann", 15.0, 2), ("bob", 30.0, 1)], schema)
    )
    assertDataFrameEqual(kills_per_game(players, min_games=2), spark.createDataFrame([("ann", 15.0, 2)], schema))


@pytest.mark.parametrize(
    ("column", "expected"), [("mapid", [("arena", 2), ("raid", 3)]), ("playlist_id", [("a", 2), ("b", 3)])]
)
def test_a_match_without_players_counts(spark: SparkSession, matches: DataFrame, column: str, expected: list) -> None:
    assertDataFrameEqual(
        most_played(matches, column), spark.createDataFrame(expected, f"{column} string, matches bigint")
    )


def test_the_rate_is_per_player_and_match(spark: SparkSession, players: DataFrame) -> None:
    expected = [("arena", 4, 4 / 3), ("raid", 3, 1.5)]  # arena wins in total, and raid for each player
    schema = "mapid string, killing_sprees bigint, sprees_per_player double"
    assertDataFrameEqual(sprees_by_map(players), spark.createDataFrame(expected, schema))


@pytest.mark.parametrize(
    ("plays", "expected"),
    [([9, 9, 7, 7, 1], [(9, 1), (9, 1), (7, 3), (7, 3)]), ([9, 8, 7, 1], [(9, 1), (8, 2), (7, 3)])],
    ids=["with ties, more than three", "without them, three"],
)
def test_top_has_three_places(spark: SparkSession, plays: list[int], expected: list[tuple[int, int]]) -> None:
    table = spark.createDataFrame([(value,) for value in plays], "plays int")
    assertDataFrameEqual(top(table, "plays"), spark.createDataFrame(expected, "plays int, place int"))


def test_each_question_reads_the_right_table(spark: SparkSession, players: DataFrame, matches: DataFrame) -> None:
    maps = spark.createDataFrame([("arena", "Breakout Arena")], "mapid string, name string")  # raid is missing
    first = {question: answer.first() for question, answer in answers(players, matches, maps).items()}
    assert first["Most kills per game"].player_gamertag == "bob"
    assert first[f"Most kills per game, with {MIN_GAMES} games or more"] is None
    assert first["Most played playlist"].playlist_id == "b"
    # A map that is not in maps stays, without a name.
    assert (first["Most played map"].mapid, first["Most played map"].name) == ("raid", None)
    assert first["Map with the most Killing Spree medals"].mapid == "arena"
    assert first["Map with the most Killing Spree medals per player and match"].mapid == "raid"


def test_main_prints_every_answer(
    spark: SparkSession, players: DataFrame, matches: DataFrame, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    players.write.parquet(str(tmp_path / "player_matches"))
    matches.write.parquet(str(tmp_path / "matches"))
    (tmp_path / "maps.csv").write_text("mapid,name\narena,Breakout Arena\nraid,\n")
    main(tmp_path, tmp_path)
    printed = capsys.readouterr().out
    maps = spark.createDataFrame([("arena", "Breakout Arena")], "mapid string, name string")
    assert answers(players, matches, maps).keys() <= set(printed.splitlines())
    assert "Breakout Arena" in printed
