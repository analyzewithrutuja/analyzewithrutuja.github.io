# Databricks notebook source
# Reporting table and ML feature table.
import os
import sys
sys.path.append(os.path.abspath("../src"))
from transforms import carrier_daily_kpis, ml_features

dbutils.widgets.text("catalog", "workspace")
schema = f"{dbutils.widgets.get('catalog')}.freight_lakehouse"
silver = spark.table(f"{schema}.silver_shipments")

carrier_daily_kpis(silver).write.mode("overwrite").saveAsTable(f"{schema}.gold_carrier_daily")
ml_features(silver).write.mode("overwrite").saveAsTable(f"{schema}.gold_late_delivery_features")

# COMMAND ----------

spark.sql(f"OPTIMIZE {schema}.silver_shipments")
display(spark.sql(f"""
  SELECT carrier, SUM(shipments) AS shipments,
         ROUND(SUM(on_time_rate * shipments) / SUM(shipments), 4) AS on_time_rate
  FROM {schema}.gold_carrier_daily GROUP BY carrier ORDER BY on_time_rate DESC
"""))
