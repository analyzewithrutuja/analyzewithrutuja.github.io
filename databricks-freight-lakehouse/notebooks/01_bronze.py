# Databricks notebook source
# Incremental ingestion with Auto Loader: only files not seen before are read.
from pyspark.sql import functions as F

dbutils.widgets.text("catalog", "workspace")
catalog = dbutils.widgets.get("catalog")
base = f"/Volumes/{catalog}/freight_lakehouse/landing"

(spark.readStream.format("cloudFiles")
    .option("cloudFiles.format", "json")
    .option("cloudFiles.schemaLocation", f"{base}/_schema/bronze")
    .load(f"{base}/events")
    .withColumn("_source_file", F.col("_metadata.file_path"))
    .withColumn("_ingested_at", F.current_timestamp())
    .writeStream
    .option("checkpointLocation", f"{base}/_checkpoints/bronze")
    .trigger(availableNow=True)
    .toTable(f"{catalog}.freight_lakehouse.bronze_events")
    .awaitTermination())
