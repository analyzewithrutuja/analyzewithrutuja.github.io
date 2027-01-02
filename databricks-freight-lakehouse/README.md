# Freight Lakehouse Pipeline (Databricks)

Medallion pipeline on synthetic shipment events: Auto Loader to bronze, cleaned and
de-duplicated silver via Delta MERGE, gold carrier KPIs and late-delivery ML features.

| Step | Notebook | What it does |
|---|---|---|
| Generate | `00_generate_data` | Synthetic events with duplicates and bad rows |
| Bronze | `01_bronze` | Incremental file ingestion (Auto Loader) |
| Silver | `02_silver` | Validation, quarantine, upsert of latest state |
| Gold | `03_gold` | Reporting and feature tables, OPTIMIZE |
| Quality | `04_quality_checks` | Fails the job on bad data |

## Run on Databricks Free Edition
1. Add this repository as a Git folder in your workspace.
2. Run `00_generate_data` with `batch_id` = 1, then notebooks 01 to 04.
3. Run `00_generate_data` with `batch_id` = 2 and repeat, to see incremental loading.
4. Create a Workflow (Jobs) with tasks 01 to 04 in order, or deploy `databricks.yml`.

Data is synthetic. Unit tests are in `tests/`.
