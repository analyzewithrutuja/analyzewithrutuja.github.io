# Databricks notebook source
# Creates the schema and volume, then drops one file of synthetic shipment events.
# Run again with a new batch_id to simulate new data arriving.
import json
import random
from datetime import datetime, timedelta

dbutils.widgets.text("catalog", "workspace")
dbutils.widgets.text("batch_id", "1")
catalog = dbutils.widgets.get("catalog")
batch_id = int(dbutils.widgets.get("batch_id"))

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.freight_lakehouse")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.freight_lakehouse.landing")
path = f"/Volumes/{catalog}/freight_lakehouse/landing/events"
dbutils.fs.mkdirs(path)

# COMMAND ----------

random.seed(batch_id)
cities = ["Phoenix", "Dallas", "Chicago", "Atlanta", "Denver", "Seattle"]
carriers = ["SwiftLine", "RoadRunner", "NorthStar", "BlueFreight"]
start = datetime(2026, 1, 1) + timedelta(days=30 * (batch_id - 1))

rows = []
for i in range(20000):
    # later batches also update shipments from earlier batches
    shipment = f"S{random.randint(1, 15000 * batch_id):07d}"
    booked = start + timedelta(minutes=random.randint(0, 40000))
    origin, destination = random.sample(cities, 2)
    rows.append({
        "shipment_id": shipment,
        "carrier": random.choice(carriers),
        "origin": origin,
        "destination": destination,
        "status": random.choice(["booked", "in_transit", "delivered", "delivered", "cancelled"]),
        "weight_kg": str(round(random.uniform(5, 2000), 1)),
        "cost_usd": str(round(random.uniform(20, 3000), 2)),
        "promised_date": (booked + timedelta(days=random.randint(1, 6))).strftime("%Y-%m-%d"),
        "event_ts": (booked + timedelta(days=random.randint(0, 7))).isoformat(),
    })

# inject problems the pipeline has to handle
for r in random.sample(rows, 300):
    r["weight_kg"] = "-1"
for r in random.sample(rows, 200):
    r["status"] = "??"
rows += random.sample(rows, 500)

with open(f"{path}/batch_{batch_id:03d}.json", "w") as f:
    f.write("\n".join(json.dumps(r) for r in rows))
print(f"wrote {len(rows)} events")
