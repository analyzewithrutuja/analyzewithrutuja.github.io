"""Build the Excel deal calculator. Blue cells are inputs; everything else is a live formula."""
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Font, PatternFill

OUT = Path(__file__).resolve().parents[1] / "output" / "deal_desk_model.xlsx"

BLUE = Font(color="0000FF")
BOLD = Font(bold=True)
WHITE_BOLD = Font(bold=True, color="FFFFFF")
INPUT_FILL = PatternFill("solid", fgColor="FFF2CC")
HEAD_FILL = PatternFill("solid", fgColor="4C6A92")
MONEY, PCT = '$#,##0;[Red]-$#,##0', '0.0%'

# row: (label, As requested, Counter offer, Stretch, format)
INPUTS = {
    4: ("List value", 500000, 500000, 500000, MONEY),
    5: ("Discount %", 0.16, 0.12, 0.19, PCT),
    6: ("Product cost", 400000, 400000, 400000, MONEY),
    7: ("Vendor rebate", 12000, 12000, 12000, MONEY),
    8: ("Backend funding rate (% of net)", 0.015, 0.015, 0.015, PCT),
    9: ("Backend probability", 0.70, 0.70, 0.70, PCT),
    10: ("Cost to serve", 11000, 11000, 11000, MONEY),
    11: ("Days to pay (terms + delay)", 72, 57, 102, "0"),
    12: ("Default probability", 0.004, 0.004, 0.004, PCT),
    13: ("Cost of capital (annual)", 0.09, 0.09, 0.09, PCT),
}
# row: (label, formula with {c} for the column letter, format)
CALCS = {
    16: ("Net revenue", "={c}4*(1-{c}5)", MONEY),
    17: ("Gross margin", "={c}16-{c}6", MONEY),
    18: ("Gross margin %", "={c}17/{c}16", PCT),
    19: ("Partner funding (rebate + expected backend)", "={c}7+{c}16*{c}8*{c}9", MONEY),
    20: ("Cost to serve", "={c}10", MONEY),
    21: ("Financing cost", "={c}16*{c}13*{c}11/365", MONEY),
    22: ("Expected bad debt", "={c}16*{c}12", MONEY),
    23: ("Contribution", "={c}17+{c}19-{c}20-{c}21-{c}22", MONEY),
    24: ("Contribution margin %", "={c}23/{c}16", PCT),
    25: ("Contribution if backend is NOT paid", "={c}23-{c}16*{c}8*{c}9", MONEY),
    26: ("Decision", '=IF({c}24>=$B$30,"Approve",IF({c}24>=$B$31,"Escalate","Rework"))', "General"),
    27: ("Max discount that still gets Approve",
         "=1-(({c}6+{c}10-{c}7)/(1-{c}13*{c}11/365-{c}12+{c}8*{c}9-$B$30))/{c}4", PCT),
}


def header(ws, row, values):
    for col, value in enumerate(values, 1):
        cell = ws.cell(row, col, value)
        cell.font, cell.fill = WHITE_BOLD, HEAD_FILL
        cell.alignment = Alignment(horizontal="center" if col > 1 else "left")


def main():
    wb = Workbook()
    ws = wb.active
    ws.title = "Deal Calculator"
    ws["A1"] = "Deal Desk calculator (example deal, synthetic numbers)"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = "Change the yellow cells. Terms assumed: requested 60 days, counter 45, stretch 90, plus 12 days late."

    header(ws, 3, ["Inputs", "As requested", "Counter offer", "Stretch ask"])
    for row, (label, *values, fmt) in INPUTS.items():
        ws.cell(row, 1, label)
        for col, value in enumerate(values, 2):
            cell = ws.cell(row, col, value)
            cell.number_format, cell.font, cell.fill = fmt, BLUE, INPUT_FILL

    header(ws, 15, ["Results", "As requested", "Counter offer", "Stretch ask"])
    for row, (label, formula, fmt) in CALCS.items():
        ws.cell(row, 1, label)
        for col, letter in enumerate("BCD", 2):
            cell = ws.cell(row, col, formula.format(c=letter))
            cell.number_format = fmt
            cell.alignment = Alignment(horizontal="right")
    for row in (23, 24, 26):
        ws.cell(row, 1).font = BOLD

    header(ws, 29, ["Guardrails (contribution margin %)", "Floor"])
    for row, label, value in ((30, "Approve at or above", 0.08), (31, "Escalate at or above", 0.04)):
        ws.cell(row, 1, label)
        cell = ws.cell(row, 2, value)
        cell.number_format, cell.font, cell.fill = PCT, BLUE, INPUT_FILL

    for word, color in (("Approve", "C6EFCE"), ("Escalate", "FFEB9C"), ("Rework", "FFC7CE")):
        ws.conditional_formatting.add(
            "B26:D26", CellIsRule(operator="equal", formula=[f'"{word}"'], fill=PatternFill("solid", bgColor=color)))
    ws.column_dimensions["A"].width = 46
    for letter in "BCD":
        ws.column_dimensions[letter].width = 17

    s = wb.create_sheet("Sensitivity")
    s["A1"] = "Contribution margin % by discount (down) and days to pay (across), using the 'As requested' deal"
    s["A1"].font = BOLD
    header(s, 3, ["Discount \\ Days"])
    days = [30, 45, 60, 75, 90, 105]
    for col, d in enumerate(days, 2):
        cell = s.cell(3, col, d)
        cell.font, cell.fill = WHITE_BOLD, HEAD_FILL
    c = "'Deal Calculator'!"
    for row, disc in enumerate([0.08, 0.10, 0.12, 0.14, 0.16, 0.18, 0.20], 4):
        s.cell(row, 1, disc).number_format = PCT
        for col in range(2, 2 + len(days)):
            letter = s.cell(3, col).column_letter
            net = f"({c}$B$4*(1-$A{row}))"
            f = (f"=({net}*(1+{c}$B$8*{c}$B$9-{c}$B$13*{letter}$3/365-{c}$B$12)"
                 f"-{c}$B$6+{c}$B$7-{c}$B$10)/{net}")
            s.cell(row, col, f).number_format = PCT
    grid = "B4:G10"
    s.conditional_formatting.add(grid, CellIsRule(
        operator="greaterThanOrEqual", formula=[f"{c}$B$30"], fill=PatternFill("solid", bgColor="C6EFCE")))
    s.conditional_formatting.add(grid, CellIsRule(
        operator="lessThan", formula=[f"{c}$B$31"], fill=PatternFill("solid", bgColor="FFC7CE")))
    s.conditional_formatting.add(grid, CellIsRule(
        operator="between", formula=[f"{c}$B$31", f"{c}$B$30"], fill=PatternFill("solid", bgColor="FFEB9C")))
    s.column_dimensions["A"].width = 18

    OUT.parent.mkdir(exist_ok=True)
    wb.save(OUT)
    print(f"saved {OUT}")


if __name__ == "__main__":
    main()
