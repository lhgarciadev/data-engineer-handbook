from collections.abc import Iterator
from pathlib import Path

import pytest
from pyspark.sql import SparkSession


@pytest.fixture(scope="session")
def data() -> Path:
    return Path(__file__).parents[3] / "intermediate-bootcamp/materials/3-spark-fundamentals/data"


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SparkSession]:
    """One session for every test, because starting it takes longer than most of them."""
    session = (
        SparkSession.builder.master("local[4]")
        # By default it is the zone of the computer: the same visit could fall on another day in another one.
        .config("spark.sql.session.timeZone", "UTC")
        # By default there are 200, made for a cluster: with little data, most of them are empty.
        .config("spark.sql.shuffle.partitions", "4")
        .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("warehouse")))
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield session
    session.stop()
