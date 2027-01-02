# Databricks notebook source
# Fails the job if any check fails.
dbutils.widgets.text("catalog", "workspace")
s = f"{dbutils.widgets.get('catalog')}.freight_lakehouse"

checks = {
    "duplicate shipment ids in silver":
        f"SELECT COUNT(*) FROM (SELECT shipment_id FROM {s}.silver_shipments GROUP BY shipment_id HAVING COUNT(*) > 1)",
    "invalid rows in silver":
        f"SELECT COUNT(*) FROM {s}.silver_shipments WHERE weight_kg <= 0 OR cost_usd < 0 OR status = '??'",
    "on-time rate out of range":
        f"SELECT COUNT(*) FROM {s}.gold_carrier_daily WHERE on_time_rate NOT BETWEEN 0 AND 1",
}
failed = {name: n for name, q in checks.items() if (n := spark.sql(q).first()[0]) > 0}

for t in ["bronze_events", "silver_shipments", "quarantine_events",
          "gold_carrier_daily", "gold_late_delivery_features"]:
    print(t, spark.table(f"{s}.{t}").count())
assert not failed, f"quality checks failed: {failed}"
print("all checks passed")
