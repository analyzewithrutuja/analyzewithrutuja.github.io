"""Extract -> clean -> master-data match -> control checks -> star schema (SQLite + CSV)."""
from pathlib import Path
import json, re, sqlite3
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, OUT = ROOT / "data" / "raw", ROOT / "data" / "model"
OUT.mkdir(parents=True, exist_ok=True)
AS_OF = "2026-11-30"

p = pd.read_csv(RAW / "projects.csv", parse_dates=["planned_start"])
m = pd.read_csv(RAW / "milestones.csv", parse_dates=["planned_date", "actual_date"])
c = pd.read_csv(RAW / "change_orders.csv")
inv = pd.read_csv(RAW / "invoices.csv")
dq = {}

# master data: one golden record per contractor
def key(name):
    return re.sub(r"\s+(llc|inc\.?)$", "", name.strip().lower())
dq["contractor_name_variants"] = int(p.contractor_name.nunique())
p["contractor_key"] = p.contractor_name.map(key)
dim_contractor = pd.DataFrame({"contractor_key": sorted(p.contractor_key.unique())})
dim_contractor["contractor_name"] = dim_contractor.contractor_key.str.title()
dq["contractor_golden_records"] = len(dim_contractor)

# data quality
dq["duplicate_invoices_removed"] = int(inv.duplicated("invoice_id").sum())
inv = inv.drop_duplicates("invoice_id")
orphan = ~inv.project_id.isin(p.project_id)
dq["orphan_invoices_quarantined"] = int(orphan.sum())
inv[orphan].to_csv(OUT / "exceptions_orphan_invoices.csv", index=False)
inv = inv[~orphan]

# change-order controls (SOX-style): approval evidence and segregation of duties
no_approver = (c.status == "Approved") & c.approved_by.isna()
self_approved = (c.status == "Approved") & (c.approved_by == c.requested_by)
c["control_exception"] = (no_approver | self_approved).astype(int)
dq["approved_without_approver"] = int(no_approver.sum())
dq["self_approved_change_orders"] = int(self_approved.sum())

# schedule variance
m["slip_days"] = (m.actual_date - m.planned_date).dt.days
m["overdue"] = (m.actual_date.isna() & (m.planned_date < AS_OF)).astype(int)

dim_project = p[["project_id", "branch_code", "project_type", "region", "state", "contractor_key", "planned_start"]]
cost = p[["project_id", "approved_budget"]].copy()
approved = c[c.status == "Approved"].groupby("project_id").amount.sum()
pending = c[c.status == "Pending"].groupby("project_id").amount.sum()
cost["approved_changes"] = cost.project_id.map(approved).fillna(0)
cost["pending_changes"] = cost.project_id.map(pending).fillna(0)
cost["actual_spend"] = cost.project_id.map(inv.groupby("project_id").amount.sum()).fillna(0).round(2)
assert abs(cost.actual_spend.sum() - inv.amount.sum()) < 1, "spend does not reconcile"
dq["spend_reconciled_to_invoices"] = True

tables = {"dim_project": dim_project, "dim_contractor": dim_contractor, "fact_cost": cost,
          "fact_milestone": m, "fact_change_order": c}
db = sqlite3.connect(ROOT / "data" / "construction_dw.db")
for name, df in tables.items():
    df = df.copy()
    for col in df.select_dtypes("datetime"):
        df[col] = df[col].dt.strftime("%Y-%m-%d")
    df.to_sql(name, db, index=False, if_exists="replace")
    df.to_csv(OUT / f"{name}.csv", index=False)
db.close()
(OUT / "data_quality_report.json").write_text(json.dumps(dq, indent=2))
print(json.dumps(dq, indent=2))
