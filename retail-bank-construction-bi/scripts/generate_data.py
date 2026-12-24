"""Generate SYNTHETIC source extracts for a retail-bank branch construction programme.
Nothing here is real client data. Defects are planted on purpose for the ETL to catch."""
from pathlib import Path
import numpy as np, pandas as pd

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
RAW.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(42)

REGIONS = {"West": ["AZ", "CA", "NV"], "Central": ["TX", "CO", "IL"], "East": ["NY", "NC", "FL"]}
TYPES = {"New Build": (2_400_000, 300), "Full Refurbishment": (850_000, 180),
         "Teller-to-Universal Banker Refit": (320_000, 90), "ATM / ADA Upgrade": (95_000, 45)}
CONTRACTORS = ["Summit Ridge Builders", "Blue Mesa Construction", "Harbor Point Contracting",
               "Ironwood Interiors", "Keystone Fitout Group", "Lakeshore General"]
VARIANTS = [str.upper, lambda s: s + " LLC", lambda s: s + " Inc.", lambda s: "  " + s + " ", str]
PHASES = ["Design", "Permitting", "Procurement", "Construction", "Handover"]
REASONS = ["Unforeseen site condition", "Design revision", "Security / vault spec",
           "Permit requirement", "Client scope add"]

projects, milestones, changes, invoices = [], [], [], []
for i in range(1, 161):
    pid = f"PRJ-{i:04d}"
    region = str(rng.choice(list(REGIONS)))
    ptype = str(rng.choice(list(TYPES), p=[.15, .35, .3, .2]))
    base, days = TYPES[ptype]
    budget = round(base * rng.uniform(.8, 1.25), -3)
    contractor = str(rng.choice(CONTRACTORS))
    start = pd.Timestamp("2025-01-06") + pd.Timedelta(days=int(rng.integers(0, 560)))
    projects.append(dict(project_id=pid, branch_code=f"BR{1000+i}", region=region,
        state=str(rng.choice(REGIONS[region])), project_type=ptype,
        contractor_name=VARIANTS[rng.integers(len(VARIANTS))](contractor),
        approved_budget=budget, planned_start=start.date()))
    day = 0
    slip = 0
    for n, (phase, share) in enumerate(zip(PHASES, [.15, .2, .1, .45, .1]), 1):
        day += int(days * share)
        slip += max(0, int(rng.normal(9 if phase == "Permitting" else 2, 8)))
        planned = start + pd.Timedelta(days=day)
        actual = planned + pd.Timedelta(days=slip)
        milestones.append(dict(project_id=pid, phase_order=n, phase=phase, planned_date=planned.date(),
            actual_date=actual.date() if actual <= pd.Timestamp("2026-11-30") else None))
    approved_co = 0
    for c in range(rng.poisson(1.4)):
        amt = round(budget * rng.uniform(.01, .07), -2)
        status = str(rng.choice(["Approved", "Pending", "Rejected"], p=[.7, .2, .1]))
        approver = None if status == "Pending" or rng.random() < .05 else str(rng.choice(["PM-A", "PM-B", "PM-C"]))
        changes.append(dict(change_order_id=f"CO-{len(changes)+1:04d}", project_id=pid,
            reason=str(rng.choice(REASONS)), amount=amt, status=status,
            requested_by=str(rng.choice(["PM-A", "PM-B", "PM-C"])), approved_by=approver))
        approved_co += amt if status == "Approved" else 0
    elapsed = np.clip((pd.Timestamp("2026-11-30") - start).days / days, 0, 1)
    spend = (budget + approved_co) * elapsed * rng.normal(1.0, .05)
    for k in range(4):
        if spend > 0:
            invoices.append(dict(invoice_id=f"INV-{len(invoices)+1:05d}", project_id=pid, amount=round(spend / 4, 2)))

# planted defects: re-keyed invoices and orphan project ids
invoices += [invoices[j] for j in rng.choice(len(invoices), 12, replace=False)]
invoices += [dict(invoice_id=f"INV-X{j}", project_id="PRJ-9999", amount=12500.0) for j in range(3)]
for name, rows in [("projects", projects), ("milestones", milestones),
                   ("change_orders", changes), ("invoices", invoices)]:
    pd.DataFrame(rows).to_csv(RAW / f"{name}.csv", index=False)
    print(name, len(rows))
