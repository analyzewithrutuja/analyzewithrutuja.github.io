import os
import sys

import pytest
from pyspark.sql import SparkSession

sys.path.append(os.path.join(os.path.dirname(__file__), "..", "src"))
from transforms import (add_types, carrier_daily_kpis, latest_per_shipment,
                        ml_features, split_valid)

COLS = ["shipment_id", "carrier", "origin", "destination", "status",
        "weight_kg", "cost_usd", "promised_date", "event_ts"]


@pytest.fixture(scope="module")
def spark():
    s = SparkSession.builder.master("local[1]").appName("tests").getOrCreate()
    yield s
    s.stop()


def make(spark, *rows):
    return spark.createDataFrame(
        [(i, "C", "A", "B", st, w, "10", "2026-01-05", ts) for i, st, w, ts in rows], COLS)


def test_bad_rows_are_rejected(spark):
    df = add_types(make(spark,
                        ("1", "delivered", "5", "2026-01-04T00:00:00"),
                        ("2", "??", "5", "2026-01-04T00:00:00"),
                        ("3", "delivered", "-1", "2026-01-04T00:00:00"),
                        ("4", "delivered", "abc", "2026-01-04T00:00:00")))
    good, bad = split_valid(df)
    assert [r.shipment_id for r in good.collect()] == ["1"]
    assert bad.count() == 3


def test_latest_event_wins(spark):
    df = add_types(make(spark,
                        ("1", "booked", "5", "2026-01-01T00:00:00"),
                        ("1", "delivered", "5", "2026-01-04T00:00:00")))
    assert latest_per_shipment(df).first().status == "DELIVERED"


def test_kpis_and_features(spark):
    df = add_types(make(spark,
                        ("1", "delivered", "5", "2026-01-04T00:00:00"),
                        ("2", "delivered", "5", "2026-01-09T00:00:00")))
    assert carrier_daily_kpis(df).count() == 2
    late = {r.shipment_id: r.is_late for r in ml_features(df).collect()}
    assert late == {"1": 0, "2": 1}
