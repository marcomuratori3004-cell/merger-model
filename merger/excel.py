"""Write the merger model to a formatted Excel workbook."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import ColorScaleRule
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TITLE = Font(size=12, bold=True, color="FFFFFF")
HEADER_FILL = PatternFill("solid", fgColor="1F3864")
SUB_FILL = PatternFill("solid", fgColor="D9E1F2")
BOLD = Font(bold=True)
NUM = '#,##0.0_);(#,##0.0);"–"_)'
EPS = '#,##0.000_);(#,##0.000);"–"_)'
PCT = '0.0%_);(0.0%);"–"_)'
MULT = '0.0"x"'


def _fmt(label: str, value) -> str:
    if isinstance(value, str):
        return "@"
    if "%" in label and "/" not in label or "premium" in label.lower() or "shareholders" in label:
        return PCT
    if "EPS" in label or "$" in label or "ratio" in label:
        return EPS
    if "P/E" in label or "/ EBITDA" in label or "EV /" in label:
        return MULT
    return NUM


def _block(ws, top: int, title: str, series: pd.Series | pd.DataFrame, width: int = 2) -> int:
    df = series.to_frame("Value") if isinstance(series, pd.Series) else series
    width = len(df.columns) + 1
    ws.cell(row=top, column=1, value=title).font = TITLE
    for c in range(1, width + 1):
        ws.cell(row=top, column=c).fill = HEADER_FILL
    r = top + 1
    if not (isinstance(series, pd.Series)):
        for j, col in enumerate(df.columns, 2):
            cell = ws.cell(row=r, column=j, value=col)
            cell.font, cell.fill, cell.alignment = BOLD, SUB_FILL, Alignment(horizontal="right")
        ws.cell(row=r, column=1).fill = SUB_FILL
        r += 1
    for label, row in df.iterrows():
        label = str(label)
        bold = label.startswith(("Pro forma", "Accretion", "Goodwill", "Enterprise", "Equity purchase"))
        ws.cell(row=r, column=1, value=label).font = Font(bold=bold)
        for j, v in enumerate(row, 2):
            cell = ws.cell(row=r, column=j, value=v if isinstance(v, str) else float(v))
            cell.number_format = _fmt(label, v)
            cell.font = Font(bold=bold)
            cell.alignment = Alignment(horizontal="right")
        r += 1
    return r + 1


def _matrix(ws, top: int, title: str, df: pd.DataFrame, row_fmt: str, col_fmt: str) -> int:
    ws.cell(row=top, column=1, value=title).font = TITLE
    for c in range(1, len(df.columns) + 2):
        ws.cell(row=top, column=c).fill = HEADER_FILL
    for j, col in enumerate(df.columns, 2):
        c = ws.cell(row=top + 1, column=j, value=float(col))
        c.number_format, c.font, c.fill = col_fmt, BOLD, SUB_FILL
    for i, (idx, row) in enumerate(df.iterrows(), top + 2):
        c = ws.cell(row=i, column=1, value=float(idx))
        c.number_format, c.font, c.fill = row_fmt, BOLD, SUB_FILL
        for j, v in enumerate(row, 2):
            ws.cell(row=i, column=j, value=float(v)).number_format = PCT
    first, last = f"B{top + 2}", f"{get_column_letter(len(df.columns) + 1)}{top + 1 + len(df)}"
    ws.conditional_formatting.add(f"{first}:{last}", ColorScaleRule(
        start_type="num", start_value=-0.05, start_color="F8696B",
        mid_type="num", mid_value=0, mid_color="FFFFFF",
        end_type="num", end_value=0.05, end_color="63BE7B"))
    return top + len(df) + 3


def build_workbook(inp, res, sens_premium_stock, sens_synergy_premium, path: str | Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = f"{inp.acquirer.name} / {inp.target.name} – merger analysis (m, except per share)"
    ws["A1"].font = Font(size=14, bold=True)
    r = _block(ws, 3, "Transaction overview", res.transaction)
    r = _block(ws, r, "Pro forma ownership", res.ownership)
    su = res.sources_uses.set_index("Item")["Amount"]
    _block(ws, r, "Sources & uses", su)
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 16

    p = wb.create_sheet("Accretion-dilution")
    _block(p, 1, "Pro forma EPS bridge", res.pro_forma)
    p.column_dimensions["A"].width = 42
    for j in range(2, 2 + res.pro_forma.shape[1]):
        p.column_dimensions[get_column_letter(j)].width = 13

    g = wb.create_sheet("PPA")
    _block(g, 1, "Purchase price allocation", res.ppa)
    g.column_dimensions["A"].width = 42
    g.column_dimensions["B"].width = 14

    s = wb.create_sheet("Sensitivity")
    nxt = _matrix(s, 1, "Y1 accretion / (dilution) – offer premium (rows) x % stock (columns)",
                  sens_premium_stock, PCT, PCT)
    _matrix(s, nxt, "Y2 accretion / (dilution) – run-rate synergies (rows) x offer premium (columns)",
            sens_synergy_premium, NUM, PCT)
    s.column_dimensions["A"].width = 18

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
