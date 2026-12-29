import time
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
    with pytest.MonkeyPatch.context() as patch:
        # Spark and Python take the zone of the computer: the same visit could fall on another day in another one.
        # The setting of Spark is not enough, because Python converts the dates of the test before.
        patch.setenv("TZ", "UTC")
        time.tzset()
        session = (
            SparkSession.builder.master("local[4]")
            # By default there are 200, made for a cluster: with little data, most of them are empty.
            .config("spark.sql.shuffle.partitions", "4")
            # By default, Spark creates its folder of tables where the tests run.
            .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("warehouse")))
            .config("spark.ui.enabled", "false")
            .getOrCreate()
        )
        yield session
        session.stop()
    time.tzset()
