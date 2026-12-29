from datetime import date, datetime

from pyspark.sql import SparkSession
from pyspark.sql import functions as F


def test_a_date_does_not_depend_on_the_computer(spark: SparkSession) -> None:
    late = datetime(2023, 1, 1, 22)  # already the 2nd in UTC, for a computer in America
    visit = spark.createDataFrame([(late, "2023-01-01 22:00:00")], "visit timestamp, written string")
    row = visit.select("visit", F.to_date("visit"), F.to_date(F.to_timestamp("written"))).collect()[0]
    assert tuple(row) == (late, date(2023, 1, 1), date(2023, 1, 1))
    assert spark.conf.get("spark.sql.session.timeZone") in ("UTC", "Etc/UTC")
