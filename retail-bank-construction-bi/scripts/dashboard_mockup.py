"""Static mockup of the proposed Power BI executive page (not a Power BI file)."""
from pathlib import Path
import sqlite3
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
db = sqlite3.connect(ROOT / "data" / "construction_dw.db")
sql = (ROOT / "sql" / "kpi_queries.sql").read_text()
kpi, slip, score, reason = [pd.read_sql(q, db) for q in sql.split(";") if q.strip()]
for t in (kpi, slip, score, reason):
    print(t.to_string(index=False), "\n")

fig = plt.figure(figsize=(14, 8), facecolor="white")
gs = fig.add_gridspec(3, 3, height_ratios=[.7, 2, 2], hspace=.55, wspace=.75)
fig.suptitle("Branch Construction Portfolio: Executive Mockup (synthetic data, as of 30 Nov 2026)", fontsize=14, weight="bold")
k = kpi.iloc[0]
cards = [("Projects", f"{k.projects:.0f}"), ("Approved budget", f"${k.budget_m}M"),
         ("Approved change orders", f"{k.change_order_pct}% of budget")]
for i, (label, val) in enumerate(cards):
    ax = fig.add_subplot(gs[0, i]); ax.axis("off")
    ax.text(.5, .65, val, ha="center", fontsize=22, weight="bold", color="#14406b")
    ax.text(.5, .1, label, ha="center", fontsize=11, color="#555")
def bars(spot, labels, values, title):
    ax = fig.add_subplot(spot)
    ax.barh(labels, values, color="#2f6f9f"); ax.invert_yaxis()
    ax.set_title(title, fontsize=11, loc="left"); ax.spines[["top", "right"]].set_visible(False)
bars(gs[1, 0], slip.phase, slip.avg_slip_days, "Avg cumulative slip by phase (days)")
bars(gs[1, 1], score.contractor_name, score.within_30_days_pct, "Handover within 30 days (%)")
bars(gs[1, 2], reason.reason, reason.approved_k, "Approved change orders ($K)")
ax = fig.add_subplot(gs[2, :]); ax.axis("off")
top = pd.read_sql("""SELECT d.branch_code AS Branch, d.project_type AS Type, d.region AS Region,
  '$'||printf('%,d',CAST(f.approved_budget+f.approved_changes AS INT)) AS 'Revised budget',
  '$'||printf('%,d',CAST(f.pending_changes AS INT)) AS 'Pending changes'
  FROM fact_cost f JOIN dim_project d USING(project_id) ORDER BY f.pending_changes DESC LIMIT 6""", db)
ax.set_title("Watchlist: largest pending change orders", fontsize=11, loc="left")
t = ax.table(cellText=top.values, colLabels=top.columns, loc="center", cellLoc="left")
t.scale(1, 1.35)
fig.savefig(ROOT / "docs" / "dashboard_mockup.png", dpi=130, bbox_inches="tight")
