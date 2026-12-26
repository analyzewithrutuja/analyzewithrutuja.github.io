"""Cloud FP&A: synthetic data, budget variance, forecast backtest, month-end accrual,
FY2026 scenarios, an Excel model with live formulas and an executive deck.

Run:  python build.py
"""
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Inches, Pt

ROOT = Path(__file__).parent
DATA, OUT = ROOT / "data", ROOT / "output"
DATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

rng = np.random.default_rng(42)
MONTHS = pd.date_range("2024-01-01", "2025-12-01", freq="MS")
SERVICES = {  # usage units per transaction, FY2024 unit rate ($)
    "Compute": (0.0200, 0.85), "Storage": (0.0500, 0.12), "Database": (0.0060, 1.40),
    "Network": (0.0300, 0.14), "AI/ML": (0.0015, 3.20),
}
UNITS = {"Payments": 1.00, "Risk": 0.45, "Data Platform": 0.60, "Merchant Tools": 0.30}


def generate():
    """Monthly actual and budget per business unit and service."""
    rows = []
    for t, month in enumerate(MONTHS):
        season = 1.18 if month.month in (11, 12) else 1.0
        for bu, size in UNITS.items():
            txns = 3.0e6 * size * (1.012 ** t) * season * rng.normal(1, 0.025)
            # budget assumes 1.0% monthly growth and a milder holiday peak
            bud_txns = 3.0e6 * size * (1.010 ** t) * (1.10 if month.month in (11, 12) else 1.0)
            for svc, (per_txn, rate) in SERVICES.items():
                ai_ramp = 1.045 ** max(t - 11, 0) if svc == "AI/ML" else 1.0  # unplanned AI adoption
                usage = txns * per_txn * ai_ramp * rng.normal(1, 0.03)
                bud_usage = bud_txns * per_txn * (1.02 ** max(t - 11, 0) if svc == "AI/ML" else 1.0)
                bud_rate = rate * (0.97 if month.year == 2025 else 1.0)
                # planned 2025 compute discount arrived in April, not January
                late = svc == "Compute" and month.year == 2025 and month.month < 4
                act_rate = (rate if late else bud_rate) * rng.normal(1, 0.008)
                rows.append((month.strftime("%Y-%m"), bu, svc, round(txns), round(usage, 1),
                             round(act_rate, 5), round(usage * act_rate, 2), round(bud_usage, 1),
                             round(bud_rate, 5), round(bud_usage * bud_rate, 2)))
    return pd.DataFrame(rows, columns=["month", "business_unit", "service", "transactions", "usage_units",
                                       "unit_rate", "actual_cost", "budget_usage", "budget_rate",
                                       "budget_cost"])


df = generate()
df.to_csv(DATA / "cloud_spend_monthly.csv", index=False)
df["rate_var"] = (df.unit_rate - df.budget_rate) * df.usage_units
df["usage_var"] = (df.usage_units - df.budget_usage) * df.budget_rate
fy25 = df[df.month.str.startswith("2025")]
by_svc = fy25.groupby("service")[["budget_cost", "actual_cost", "usage_var", "rate_var"]].sum()
by_svc = by_svc.loc[list(SERVICES)]

# ---- forecast backtest: stand at end of June 2025, forecast Jul-Dec 2025 ----
total = df.groupby("month").actual_cost.sum()
txn = df.drop_duplicates(["month", "business_unit"]).groupby("month").transactions.sum()
train, test = total.index[:18], total.index[18:]
# only data up to June 2025: year-on-year growth, and the holiday uplift seen in 2024
growth = (txn[train[12:18]].sum() / txn[train[0:6]].sum()) ** (1 / 12) - 1
holiday_uplift = txn[["2024-11", "2024-12"]].mean() / txn[["2024-09", "2024-10"]].mean()
cpt = (total[train[-3:]] / txn[train[-3:]]).mean()
steps = np.arange(1, 7)
base_txn = txn[train[-3:]].mean() * (1 + growth) ** (steps + 1)
preds = pd.DataFrame({
    "Last month flat": np.repeat(total[train[-1]], 6),
    "3-month run rate": np.repeat(total[train[-3:]].mean(), 6),
    "Driver-based (transactions x cost per txn)": base_txn * cpt * np.where(test.str[-2:].isin(["11", "12"]), holiday_uplift, 1),
}, index=test)
mape = preds.apply(lambda p: (abs(p - total[test]) / total[test]).mean() * 100)

# ---- month-end close: accrue December from 25 days of usage ----
dec = df[df.month == "2025-12"].groupby("service").actual_cost.sum().loc[list(SERVICES)]
daily = {s: rng.dirichlet(np.full(31, 60)) * v for s, v in dec.items()}
accrual = pd.DataFrame({"days_1_to_25": {s: d[:25].sum() for s, d in daily.items()}, "final_invoice": dec})
accrual["accrual_estimate"] = accrual.days_1_to_25 / 25 * 31
accrual["true_up"] = accrual.final_invoice - accrual.accrual_estimate

# ---- Excel model ----
BOLD, HEAD = Font(bold=True), PatternFill("solid", fgColor="1F3A5F")
INPUT = PatternFill("solid", fgColor="FFF2CC")
MONEY, PCT = '$#,##0;($#,##0)', '0.0%'


def header(ws, row, values):
    for c, v in enumerate(values, 1):
        cell = ws.cell(row, c, v)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), HEAD
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def widths(ws, *w):
    for i, x in enumerate(w, 1):
        ws.column_dimensions[get_column_letter(i)].width = x


wb = Workbook()
data = wb.active
data.title = "Data"
cols = list(pd.read_csv(DATA / "cloud_spend_monthly.csv").columns)
header(data, 1, cols)
for r in df[cols].itertuples(index=False):
    data.append(list(r))
widths(data, *[16] * len(cols))
data.freeze_panes = "A2"
n = len(df) + 1
col = {c: f"Data!${get_column_letter(i)}$2:${get_column_letter(i)}${n}" for i, c in enumerate(cols, 1)}

v = wb.create_sheet("Variance_FY25", 0)
v["A1"], v["A1"].font = "FY2025 budget vs actual by service (positive variance = overspend)", BOLD
header(v, 3, ["Service", "Budget", "Actual", "Variance", "Variance %", "Usage-driven", "Rate-driven", "Check"])
fy = f'{col["month"]},"2025-*",{col["service"]},$A{{r}}'
first = 4
for i, s in enumerate(SERVICES):
    r = first + i
    crit = fy.format(r=r)
    mask = f'(LEFT({col["month"]},4)="2025")*({col["service"]}=$A{r})'
    v.append([])
    v.cell(r, 1, s)
    v.cell(r, 2, f"=SUMIFS({col['budget_cost']},{crit})")
    v.cell(r, 3, f"=SUMIFS({col['actual_cost']},{crit})")
    v.cell(r, 4, f"=C{r}-B{r}")
    v.cell(r, 5, f"=D{r}/B{r}")
    v.cell(r, 6, f"=SUMPRODUCT({mask}*({col['usage_units']}-{col['budget_usage']})*{col['budget_rate']})")
    v.cell(r, 7, f"=SUMPRODUCT({mask}*({col['unit_rate']}-{col['budget_rate']})*{col['usage_units']})")
    v.cell(r, 8, f"=ROUND(D{r}-F{r}-G{r},-1)")
last = first + len(SERVICES) - 1
t = last + 1
v.cell(t, 1, "Total").font = BOLD
for c in "BCDFG":
    v[f"{c}{t}"] = f"=SUM({c}{first}:{c}{last})"
    v[f"{c}{t}"].font = BOLD
v[f"E{t}"] = f"=D{t}/B{t}"
for r in range(first, t + 1):
    for c in "BCDFGH":
        v[f"{c}{r}"].number_format = MONEY
    v[f"E{r}"].number_format = PCT
widths(v, 16, 16, 16, 14, 12, 14, 14, 8)

# FY26 scenarios driven by editable inputs
f = wb.create_sheet("FY26_Forecast", 1)
f["A1"], f["A1"].font = "FY2026 cloud spend scenarios (yellow cells are assumptions: edit them)", BOLD
q4 = total.index[-3:]
base_monthly_txn = float(txn[["2025-09", "2025-10"]].mean())  # pre-holiday run rate
base_cpt = float((total[q4] / txn[q4]).mean())
header(f, 3, ["Assumption", "Low", "Base", "High"])
assumptions = [
    ("Monthly transactions, Sep-Oct 2025 average", [base_monthly_txn] * 3, "#,##0"),
    ("Monthly transaction growth", [0.006, 0.012, 0.018], PCT),
    ("Cost per transaction, Q4 2025", [base_cpt] * 3, "$0.0000"),
    ("Annual cost per transaction change (mix, AI adoption)", [0.00, 0.04, 0.09], PCT),
    ("Share of spend under commitment discount", [0.40, 0.40, 0.40], PCT),
    ("Commitment discount rate", [0.20, 0.20, 0.20], PCT),
    ("Nov-Dec holiday uplift (from 2024)", [float(holiday_uplift)] * 3, "0.00x"),
]
for i, (name, vals, fmt) in enumerate(assumptions):
    r = 4 + i
    f.cell(r, 1, name)
    for j, val in enumerate(vals):
        c = f.cell(r, 2 + j, val)
        c.fill, c.number_format = INPUT, fmt
header(f, 11, ["Month", "Low", "Base", "High"])
for m in range(1, 13):
    r = 11 + m
    f.cell(r, 1, pd.Timestamp(2026, m, 1).strftime("%b 2026"))
    for c in "BCD":
        holiday = f"*{c}$10" if m in (11, 12) else ""
        f[f"{c}{r}"] = f"={c}$4*(1+{c}$5)^{m + 2}{holiday}*{c}$6*(1+{c}$7*{m}/12)"
        f[f"{c}{r}"].number_format = MONEY
for r, label, formula in [
    (24, "FY2026 before new discounts", "=SUM({c}12:{c}23)"),
    (25, "Commitment discount savings", "={c}24*{c}8*{c}9"),
    (26, "FY2026 forecast after savings", "={c}24-{c}25"),
    (27, "Change vs FY2025 actual", f"={{c}}26/Variance_FY25!$C${t}-1"),
]:
    f.cell(r, 1, label).font = BOLD
    for c in "BCD":
        f[f"{c}{r}"] = formula.format(c=c)
        f[f"{c}{r}"].number_format = PCT if r == 27 else MONEY
widths(f, 52, 16, 16, 16)

b = wb.create_sheet("Forecast_Backtest", 2)
header(b, 1, ["Month", "Actual", *preds.columns])
for i, m in enumerate(test):
    b.append([m, float(total[m]), *map(float, preds.loc[m])])
b.append(["MAPE"])
for j, name in enumerate(preds.columns):
    L = get_column_letter(3 + j)
    b.cell(8, 3 + j, f"=SUMPRODUCT(ABS({L}2:{L}7-$B$2:$B$7)/$B$2:$B$7)/6").number_format = PCT
for r in range(2, 8):
    for c in "BCDE":
        b[f"{c}{r}"].number_format = MONEY
widths(b, 12, 16, 18, 18, 24)

a = wb.create_sheet("Month_End_Accrual", 3)
header(a, 1, ["Service", "Billed days 1-25", "Accrual estimate (31 days)", "Final invoice", "True-up", "True-up %"])
for i, (s, row) in enumerate(accrual.iterrows()):
    r = 2 + i
    a.append([s, float(row.days_1_to_25), f"=B{r}/25*31", float(row.final_invoice), f"=D{r}-C{r}", f"=E{r}/C{r}"])
a.append(["Total", "=SUM(B2:B6)", "=SUM(C2:C6)", "=SUM(D2:D6)", "=D7-C7", "=E7/C7"])
for r in range(2, 8):
    for c in "BCDE":
        a[f"{c}{r}"].number_format = MONEY
    a[f"F{r}"].number_format = PCT
widths(a, 14, 18, 26, 16, 12, 12)
for ws in (v, f, b, a):
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
wb.save(OUT / "cloud_fpa_model.xlsx")


# ---- executive deck ----
def scenario(growth_m, cpt_chg):
    months = [base_monthly_txn * (1 + growth_m) ** (m + 2) * (holiday_uplift if m in (11, 12) else 1)
              * base_cpt * (1 + cpt_chg * m / 12) for m in range(1, 13)]
    return sum(months) * (1 - 0.40 * 0.20)


scen = {"Low": scenario(0.006, 0.0), "Base": scenario(0.012, 0.04), "High": scenario(0.018, 0.09)}
bud, act = by_svc.budget_cost.sum(), by_svc.actual_cost.sum()
var = act - bud
ai = by_svc.loc["AI/ML"]
ai_var = ai.actual_cost - ai.budget_cost
fy24 = df[df.month.str.startswith("2024")]
cpt24 = fy24.actual_cost.sum() / txn[txn.index.str.startswith("2024")].sum()
cpt25 = act / txn[txn.index.str.startswith("2025")].sum()
best = mape.idxmin()

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
NAVY = RGBColor(0x1F, 0x3A, 0x5F)


def slide(title, bullets):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    box = s.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.9)).text_frame
    box.word_wrap = True
    p = box.paragraphs[0]
    p.text, p.font.size, p.font.bold, p.font.color.rgb = title, Pt(26), True, NAVY
    body = s.shapes.add_textbox(Inches(0.6), Inches(1.5), Inches(4.6), Inches(5.2)).text_frame
    body.word_wrap = True
    for i, line in enumerate(bullets):
        q = body.paragraphs[0] if i == 0 else body.add_paragraph()
        q.text, q.font.size, q.space_after = "• " + line, Pt(17), Pt(14)
    note = s.shapes.add_textbox(Inches(0.6), Inches(6.9), Inches(12), Inches(0.35)).text_frame.paragraphs[0]
    note.text, note.font.size = "Portfolio project on synthetic data for a fictional company.", Pt(10)
    return s


def chart(s, kind, cats, series, fmt='$#,##0.0,,"M"', labels=False):
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals in series:
        cd.add_series(name, [float(x) for x in vals])
    g = s.shapes.add_chart(kind, Inches(5.5), Inches(1.5), Inches(7.3), Inches(5.2), cd).chart
    g.has_title = False
    g.font.size = Pt(12)
    g.value_axis.tick_labels.number_format = fmt
    g.value_axis.tick_labels.number_format_is_linked = False
    g.value_axis.has_major_gridlines = False
    if len(series) > 1:
        g.has_legend, g.legend.position, g.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
    else:
        g.has_legend = False
    if labels:
        g.plots[0].has_data_labels = True
        g.plots[0].data_labels.number_format = fmt
        g.plots[0].data_labels.number_format_is_linked = False


def m(x):
    return f"${x / 1e6:,.2f}M"


s = slide(f"FY2025 cloud spend ran {m(var)} ({var / bud:.1%}) over budget",
          [f"Actual {m(act)} vs budget {m(bud)}",
           f"Usage drove {m(by_svc.usage_var.sum())}; unit rates drove {m(by_svc.rate_var.sum())}",
           f"AI/ML was {m(ai_var)} of the gap ({ai_var / var:.0%})",
           "Action: budget AI/ML from its own adoption drivers and review it monthly"])
chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, list(SERVICES),
      [("Budget", by_svc.budget_cost), ("Actual", by_svc.actual_cost)])

s = slide("A transaction-driven forecast beat flat run-rate methods" if best.startswith("Driver")
          else f"{best} had the lowest forecast error",
          [f"Six-month holdout, Jul-Dec 2025",
           *[f"{k.split(' (')[0]}: {x:.1f}% MAPE" for k, x in mape.items()],
           f"Cost per transaction moved from ${cpt24:.4f} (FY24) to ${cpt25:.4f} (FY25)"])
chart(s, XL_CHART_TYPE.LINE, [pd.Timestamp(x).strftime("%b") for x in test],
      [("Actual", total[test]), *[(k.split(' (')[0], preds[k]) for k in preds]], fmt='$#,##0,"K"')

s = slide(f"FY2026 base case: {m(scen['Base'])}, range {m(scen['Low'])} to {m(scen['High'])}",
          ["Drivers: transaction growth, cost per transaction, commitment discounts",
           "Base: 1.2% monthly growth, +4% unit cost drift over the year",
           "Assumes 20% discount on 40% of spend; this is an assumption, not a vendor quote",
           "Action: confirm growth with product teams and coverage with engineering"])
chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, ["FY25 actual", *scen], [("Spend", [act, *scen.values()])], labels=True)

gap = accrual.true_up.sum()
s = slide(f"Month-end accrual from 25 days landed within {abs(gap) / accrual.accrual_estimate.sum():.1%} of invoice",
          [f"December accrual {m(accrual.accrual_estimate.sum())} vs invoice {m(dec.sum())}",
           "Method: 25 days billed, scaled to 31 days",
           "Risk: a late-month usage spike would be missed",
           "Action: flag any service whose true-up exceeds 3%"])
chart(s, XL_CHART_TYPE.COLUMN_CLUSTERED, list(SERVICES),
      [("Accrual estimate", accrual.accrual_estimate), ("Final invoice", accrual.final_invoice)], fmt='$#,##0,"K"')
prs.save(OUT / "cloud_fpa_executive_review.pptx")

print(by_svc.round(0))
print(f"budget {bud:,.0f} actual {act:,.0f} var {var:,.0f} {var / bud:.2%} ai_share {ai_var / var:.1%}")
print(f"usage {by_svc.usage_var.sum():,.0f} rate {by_svc.rate_var.sum():,.0f} cpt {cpt24:.4f} {cpt25:.4f}")
print(mape.round(2))
print({k: round(x) for k, x in scen.items()})
print(accrual.round(0), gap / accrual.accrual_estimate.sum())
