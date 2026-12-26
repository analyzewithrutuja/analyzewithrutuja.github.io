"""Generate a synthetic B2B IT-reseller quote book (customers + deals).

All data is made up. Relationships (deeper discount -> higher win rate, some
segments pay late) are built in on purpose so the analysis has something to find.
"""
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_CUSTOMERS = 320
N_DEALS = 2400
RAW = Path(__file__).resolve().parents[1] / "data"

# category: (cost as share of list, vendor rebate on cost, backend funding on net)
CATEGORIES = {
    "Hardware": (0.80, 0.030, 0.015),
    "Software": (0.76, 0.020, 0.030),
    "Cloud": (0.79, 0.010, 0.050),
    "Services": (0.62, 0.000, 0.000),
}
# segment: (typical list value, extra days paid beyond terms, annual default rate)
SEGMENTS = {
    "Enterprise": (260_000, 12, 0.004),
    "Commercial": (90_000, 7, 0.012),
    "Public Sector": (150_000, 18, 0.001),
    "SMB": (35_000, 10, 0.030),
}


def main():
    rng = np.random.default_rng(SEED)
    RAW.mkdir(parents=True, exist_ok=True)

    segment = rng.choice(list(SEGMENTS), N_CUSTOMERS, p=[0.18, 0.37, 0.15, 0.30])
    customers = pd.DataFrame({
        "customer_id": [f"C{i:04d}" for i in range(1, N_CUSTOMERS + 1)],
        "segment": segment,
        "first_year": rng.choice([2022, 2023, 2024, 2025], N_CUSTOMERS, p=[0.35, 0.25, 0.22, 0.18]),
        # days this customer usually pays after the due date
        "habitual_delay_days": [max(0, round(rng.normal(SEGMENTS[s][1], 8))) for s in segment],
    })

    tenure = (2026 - customers.first_year).to_numpy()
    weights = tenure / tenure.sum()
    rows = []
    for i in range(1, N_DEALS + 1):
        # customers quote in proportion to how long they've been around, on a date
        # after they joined, so every cohort has the same quoting rate per year
        c = customers.iloc[rng.choice(N_CUSTOMERS, p=weights)]
        first = pd.Timestamp(year=int(c.first_year), month=1, day=1)
        quote_date = first + pd.Timedelta(days=int(rng.integers((pd.Timestamp("2025-12-31") - first).days + 1)))
        category = rng.choice(list(CATEGORIES), p=[0.40, 0.25, 0.20, 0.15])
        cost_ratio, rebate_rate, backend_rate = CATEGORIES[category]
        typical, _, default_rate = SEGMENTS[c.segment]
        list_value = round(float(typical * rng.lognormal(0, 0.55)), 2)
        competitor = rng.choice(["None", "Incumbent", "Low-cost bidder"], p=[0.40, 0.35, 0.25])
        pressure = {"None": 0.0, "Incumbent": 0.02, "Low-cost bidder": 0.05}[competitor]
        discount = float(np.clip(rng.normal(0.11 + pressure, 0.05), 0, 0.30))
        terms = int(rng.choice([30, 45, 60, 90], p=[0.55, 0.20, 0.17, 0.08]))

        # win probability rises with discount, falls with competition
        z = -0.55 + 11 * (discount - 0.11) - 9 * pressure + 0.004 * (terms - 30)
        won = rng.random() < 1 / (1 + np.exp(-z))

        rows.append({
            "deal_id": f"D{i:05d}",
            "customer_id": c.customer_id,
            "quote_date": quote_date.date(),
            "category": category,
            "competitor": competitor,
            "list_value": list_value,
            "discount_pct": round(discount, 4),
            "product_cost": round(list_value * cost_ratio * float(rng.normal(1, 0.015)), 2),
            "vendor_rebate": round(list_value * cost_ratio * rebate_rate, 2),
            "backend_funding": round(list_value * (1 - discount) * backend_rate, 2),
            # probability the partner program target is hit and backend is paid
            "backend_probability": round(float(rng.uniform(0.55, 0.95)), 2),
            "cost_to_serve": round(list_value * float(rng.uniform(0.012, 0.035)), 2),
            "payment_terms_days": terms,
            "expected_days_to_pay": terms + int(c.habitual_delay_days),
            "default_probability": default_rate,
            "outcome": "Won" if won else "Lost",
        })

    deals = pd.DataFrame(rows).sort_values("quote_date")
    customers.to_csv(RAW / "customers.csv", index=False)
    deals.to_csv(RAW / "deals.csv", index=False)
    print(f"{len(customers)} customers, {len(deals)} deals, win rate {(deals.outcome == 'Won').mean():.1%}")


if __name__ == "__main__":
    main()
