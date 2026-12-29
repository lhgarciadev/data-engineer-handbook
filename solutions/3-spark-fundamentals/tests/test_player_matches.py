from collections.abc import Iterator
from pathlib import Path

import pytest
from player_matches import configure, load_sources, main, player_matches
from pyspark.errors import NumberFormatException
from pyspark.sql import SparkSession
from pyspark.testing import assertDataFrameEqual

SETTINGS = ["spark.sql.autoBroadcastJoinThreshold", "spark.sql.requireAllClusterKeysForCoPartition"]
HEADERS = {
    "matches": "match_id,mapid,playlist_id",
    "match_details": "match_id,player_gamertag,player_total_kills",
    "medals_matches_players": "match_id,player_gamertag,medal_id,count",
    "medals": "medal_id,name",
    "maps": "mapid,name",
}
ROWS = {
    "matches": ["m1,arena,ranked", "m2,unnamed,social", "m3,arena,social"],  # nobody in m3
    "match_details": ["m1,ann,10", "m1,bob,4", "m2,ann,7"],
    # ann has three medals in m1, bob has none, and cid is not in match_details.
    "medals_matches_players": [
        "m1,ann,spree,2",
        "m1,ann,headshot,5",
        "m1,ann,secret,1",
        "m2,ann,headshot,1",
        "m2,cid,spree,1",
    ],
    "medals": ["spree,Killing Spree", "headshot,Headshot", "secret,"],
    "maps": ["arena,Breakout Arena", "unnamed,"],
}
RESULT = (
    "match_id string, player_gamertag string, playlist_id string, mapid string, map string, "
    "kills int, medals bigint, killing_sprees bigint"
)
EXPECTED = [
    ("m1", "ann", "ranked", "arena", "Breakout Arena", 10, 8, 2),
    ("m1", "bob", "ranked", "arena", "Breakout Arena", 4, 0, 0),
    ("m2", "ann", "social", "unnamed", None, 7, 1, 0),
    ("m2", "cid", "social", "unnamed", None, None, 1, 1),
]


def write(folder: Path, **changes: list[str]) -> Path:
    folder.mkdir(exist_ok=True)
    for name, rows in (ROWS | changes).items():
        (folder / f"{name}.csv").write_text("\n".join([HEADERS[name], *rows]) + "\n")
    return folder


@pytest.fixture
def session(spark: SparkSession) -> Iterator[SparkSession]:
    configure(spark)
    yield spark
    for setting in SETTINGS:
        spark.conf.unset(setting)


def test_each_player_of_a_match_has_one_row_and_the_big_tables_do_not_move(
    session: SparkSession, tmp_path: Path
) -> None:
    result = player_matches(load_sources(session, write(tmp_path / "data"), tmp_path / "out"))
    plan = result._jdf.queryExecution().executedPlan().toString()  # before running it: later it has two versions
    assert plan.count("Exchange hashpartitioning") == 1  # only the result of the full join, before matches
    assert plan.count("BroadcastExchange") == 2  # medals and maps
    assertDataFrameEqual(result, session.createDataFrame(EXPECTED, RESULT))


def test_a_rerun_replaces_everything(spark: SparkSession, tmp_path: Path) -> None:
    data, out = write(tmp_path / "data"), tmp_path / "out"
    main(out, data)
    assert [spark.conf.get(setting) for setting in SETTINGS] == [
        "-1",
        "false",
    ]  # main does not leave them to the caller
    write(data, match_details=["m1,ann,11", "m2,ann,7"])  # one corrected, and bob is gone
    main(out, data)
    corrected = [EXPECTED[0][:5] + (11, 8, 2), *EXPECTED[2:]]
    assertDataFrameEqual(spark.read.parquet(str(out / "player_matches")), spark.createDataFrame(corrected, RESULT))


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"match_details": []}, "match_details: 0 rows"),
        ({"matches": [*ROWS["matches"], "m1,arena,social"]}, "matches: 4 rows and 3"),
        ({"match_details": ["m1,ann,10", ",bob,4"]}, "match_details: 2 rows and 1"),
        ({"match_details": ["m1,ann,10", "m1,bob,"]}, "match_details: 1 rows with a null"),
        ({"medals_matches_players": ["m1,ann,spree,"]}, "medals_matches_players: 1 rows with a null"),
        ({"match_details": ["m1,ann,10", "m9,bob,4"]}, "match_details: 1 rows have a match_id"),
        ({"medals": ["spree,Killing Spree", "secret,"]}, "medals_matches_players: 2 rows have a medal_id"),
        ({"maps": ["arena,Breakout Arena"]}, "matches: 1 rows have a mapid"),
        ({"medals_matches_players": ["m9,ann,spree,2"]}, "medals_matches_players: 1 rows have a match_id"),
    ],
)
def test_a_source_that_is_not_complete_fails(
    session: SparkSession, tmp_path: Path, changes: dict[str, list[str]], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        load_sources(session, write(tmp_path / "data", **changes), tmp_path / "out")


def test_kills_that_are_not_a_number_fail(session: SparkSession, tmp_path: Path) -> None:
    data = write(tmp_path / "data", match_details=["m1,ann,ten"])
    with pytest.raises(NumberFormatException):
        load_sources(session, data, tmp_path / "out")
    assert not (tmp_path / "out").exists()  # it failed before replacing any table
