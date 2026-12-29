from pathlib import Path

import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

# What one row is in each file of the homework. The joins depend on it: a player has several medals in a match.
KEYS = {
    "matches": ["match_id"],
    "match_details": ["match_id", "player_gamertag"],
    "medals_matches_players": ["match_id", "player_gamertag", "medal_id"],
    "medals": ["medal_id"],
    "maps": ["mapid"],
}


@pytest.mark.parametrize("name", KEYS)
def test_each_source_has_one_row_per_key(spark: SparkSession, data: Path, name: str) -> None:
    source = spark.read.csv(str(data / f"{name}.csv"), header=True)
    # count_distinct leaves out a key with a null, so the two only match without nulls and without repeated rows.
    rows, keys = source.agg(F.count("*"), F.count_distinct(*KEYS[name])).collect()[0]
    assert rows == keys > 0
