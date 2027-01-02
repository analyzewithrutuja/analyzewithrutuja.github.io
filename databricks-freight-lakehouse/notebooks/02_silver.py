# Databricks notebook source
# Streams new bronze rows, quarantines bad ones, and MERGEs the latest state per shipment.
import os
import sys
sys.path.append(os.path.abspath("../src"))
from transforms import add_types, split_valid, latest_per_shipment

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
schema = f"{catalog}.freight_lakehouse"
base = f"/Volumes/{catalog}/freight_lakehouse/landing"

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {schema}.silver_shipments (
  shipment_id STRING, carrier STRING, origin STRING, destination STRING, status STRING,
  weight_kg DOUBLE, cost_usd DOUBLE, promised_date DATE, event_ts TIMESTAMP
) USING DELTA CLUSTER BY (carrier, event_ts)
""")

# COMMAND ----------

def upsert(batch_df, batch_id):
    good, bad = split_valid(add_types(batch_df))
    # txnAppId/txnVersion stop a retried batch from appending rejects twice
    (bad.write.format("delta").mode("append")
        .option("txnAppId", "silver_rejects").option("txnVersion", batch_id)
        .saveAsTable(f"{schema}.quarantine_events"))
    latest_per_shipment(good).createOrReplaceTempView("updates")
    batch_df.sparkSession.sql(f"""
        MERGE INTO {schema}.silver_shipments t USING updates s
        ON t.shipment_id = s.shipment_id
        WHEN MATCHED AND s.event_ts > t.event_ts THEN UPDATE SET *
        WHEN NOT MATCHED THEN INSERT *
    """)

(spark.readStream.table(f"{schema}.bronze_events")
    .writeStream
    .foreachBatch(upsert)
    .option("checkpointLocation", f"{base}/_checkpoints/silver")
    .trigger(availableNow=True)
    .start()
    .awaitTermination())
