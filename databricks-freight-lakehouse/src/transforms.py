"""Pure DataFrame transforms, shared by the notebooks and the tests."""
from pyspark.sql import DataFrame, Window
from pyspark.sql import functions as F

VALID_STATUS = ["BOOKED", "IN_TRANSIT", "DELIVERED", "CANCELLED"]


def add_types(df: DataFrame) -> DataFrame:
    """Cast raw string columns. Values that cannot be cast become null."""
    return df.selectExpr(
        "shipment_id",
        "carrier",
        "origin",
        "destination",
        "upper(trim(status)) AS status",
        "try_cast(weight_kg AS double) AS weight_kg",
        "try_cast(cost_usd AS double) AS cost_usd",
        "try_cast(promised_date AS date) AS promised_date",
        "try_cast(event_ts AS timestamp) AS event_ts",
    )


def is_valid():
    rule = (
        F.col("shipment_id").isNotNull()
        & F.col("event_ts").isNotNull()
        & F.col("status").isin(VALID_STATUS)
        & (F.col("weight_kg") > 0)
        & (F.col("cost_usd") >= 0)
    )
    return F.coalesce(rule, F.lit(False))


def split_valid(df: DataFrame):
    """Return (good rows, rejected rows)."""
    return df.filter(is_valid()), df.filter(~is_valid())


def latest_per_shipment(df: DataFrame) -> DataFrame:
    """Keep only the newest event for each shipment."""
    w = Window.partitionBy("shipment_id").orderBy(F.col("event_ts").desc())
    return df.withColumn("_rn", F.row_number().over(w)).filter("_rn = 1").drop("_rn")


def carrier_daily_kpis(df: DataFrame) -> DataFrame:
    delivered = df.filter("status = 'DELIVERED'").withColumn(
        "delivery_date", F.to_date("event_ts")
    )
    on_time = (F.col("delivery_date") <= F.col("promised_date")).cast("int")
    return delivered.groupBy("carrier", "delivery_date").agg(
        F.count("*").alias("shipments"),
        F.round(F.avg(on_time), 4).alias("on_time_rate"),
        F.round(F.sum("cost_usd"), 2).alias("total_cost_usd"),
        F.round(F.sum("cost_usd") / F.sum("weight_kg"), 4).alias("cost_per_kg"),
    )


def ml_features(df: DataFrame) -> DataFrame:
    """One row per delivered shipment, labelled late or not, for a late-delivery model."""
    return df.filter("status = 'DELIVERED'").select(
        "shipment_id",
        "carrier",
        "origin",
        "destination",
        "weight_kg",
        "cost_usd",
        F.dayofweek("promised_date").alias("promised_dow"),
        (F.to_date("event_ts") > F.col("promised_date")).cast("int").alias("is_late"),
    )
