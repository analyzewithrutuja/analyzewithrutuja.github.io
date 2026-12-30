"""Rubric-based audit of AI-style statements about a sales dataset (all data synthetic).

Run: python evaluate.py
Writes data/orders.csv, data/claims.csv, outputs/evaluation_log.csv and outputs/summary.md.
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
(ROOT / "data").mkdir(exist_ok=True)
(ROOT / "outputs").mkdir(exist_ok=True)

rng = np.random.default_rng(42)
n = 1200
orders = pd.DataFrame({
    "order_id": np.arange(1, n + 1),
    "region": rng.choice(["North", "South", "East", "West"], n, p=[.3, .2, .25, .25]),
    "channel": rng.choice(["Online", "Store"], n, p=[.6, .4]),
    "quarter": rng.choice(["Q1", "Q2", "Q3", "Q4"], n),
    "revenue": rng.gamma(4, 30, n).round(2),
    "returned": rng.random(n) < .09,
})
orders.to_csv(ROOT / "data" / "orders.csv", index=False)


def truth(metric, column=None, value=None):
    d = orders if column is None else orders[orders[column] == value]
    return {
        "orders": len(d),
        "revenue": d["revenue"].sum(),
        "avg_order": d["revenue"].mean(),
        "return_rate": d["returned"].mean() * 100,
    }[metric]


SEGMENTS = [(None, None)] + [("region", r) for r in ["North", "South", "East", "West"]] \
    + [("channel", c) for c in ["Online", "Store"]] + [("quarter", q) for q in ["Q1", "Q2", "Q3", "Q4"]]
TEXT = {
    "orders": "{seg} had {v:,.0f} orders.",
    "revenue": "{seg} brought in ${v:,.0f} in revenue.",
    "avg_order": "{seg} averaged ${v:,.2f} per order.",
    "return_rate": "{seg} had a return rate of {v:.1f}%.",
}

# Numeric claims: every 4th one carries a deliberately planted error.
claims = []
metrics = list(TEXT)
for i in range(44):
    metric = metrics[i % 4]
    column, value = SEGMENTS[i % 11]
    stated = truth(metric, column, value)
    if i % 4 == 3 or i % 13 == 5:
        stated *= 1.18
    stated = round(stated, {"orders": 0, "revenue": 0, "avg_order": 2, "return_rate": 1}[metric])
    claims.append({
        "claim": TEXT[metric].format(seg=value or "The business", v=stated),
        "type": "numeric", "metric": metric, "column": column, "value": value,
        "stated": stated, "verdict": None, "rationale": None,
    })

# Judgement claims: these cannot be settled by recomputing one number.
JUDGEMENT = [
    ("Online orders are returned less often because online shoppers are more loyal.", "Unsupported",
     "The data has no loyalty field, so the stated cause cannot be tested."),
    ("Revenue will keep growing next year.", "Unsupported",
     "One year of quarterly data gives no basis for a forecast."),
    ("A marketing campaign drove the strongest quarter.", "Unsupported",
     "No campaign or spend data exists in the table."),
    ("North customers are more satisfied than South customers.", "Unsupported",
     "No satisfaction measure was collected."),
    ("Returns are caused by shipping delays.", "Unsupported",
     "There are no shipping dates or return reasons."),
    ("The company should be proud of its brand heritage.", "Irrelevant",
     "Does not answer a question about sales or returns."),
    ("Retail has existed for thousands of years.", "Irrelevant",
     "General background with no link to this dataset."),
    ("Online was the only sales channel.", "Inconsistent",
     "Conflicts with the Store orders in the data and with claims about Store."),
    ("Every region had zero returns.", "Inconsistent",
     "Conflicts with the returned flag and with the return-rate claims."),
    ("The table records orders by region, channel and quarter.", "Accurate",
     "All three fields are present in the table."),
]
for text, verdict, why in JUDGEMENT:
    claims.append({"claim": text, "type": "judgement", "metric": None, "column": None,
                   "value": None, "stated": None, "verdict": verdict, "rationale": why})

claims = pd.DataFrame(claims)
claims.insert(0, "claim_id", range(1, len(claims) + 1))
claims[["claim_id", "claim"]].to_csv(ROOT / "data" / "claims.csv", index=False)


def judge(row):
    if row["type"] == "judgement":
        return row["verdict"], row["rationale"]
    column = row["column"] if isinstance(row["column"], str) else None
    actual = truth(row["metric"], column, row["value"] if column else None)
    tolerance = {"orders": 0, "revenue": 0.5, "avg_order": 0.005, "return_rate": 0.05}[row["metric"]]
    if abs(row["stated"] - actual) <= tolerance + 1e-9:
        return "Accurate", f"Matches the recomputed value ({actual:,.2f})."
    return "Inaccurate", f"States {row['stated']:,.2f}; the data gives {actual:,.2f}."


claims[["verdict", "rationale"]] = claims.apply(judge, axis=1, result_type="expand")
log = claims[["claim_id", "claim", "type", "verdict", "rationale"]]
log.to_csv(ROOT / "outputs" / "evaluation_log.csv", index=False)

counts = log["verdict"].value_counts()
lines = ["# Evaluation summary", "",
         f"{len(log)} statements reviewed: {(log['type'] == 'numeric').sum()} recomputed by code, "
         f"{(log['type'] == 'judgement').sum()} judged against the rubric.", "",
         "| Verdict | Count |", "|---|---|"]
lines += [f"| {v} | {c} |" for v, c in counts.items()]
(ROOT / "outputs" / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
