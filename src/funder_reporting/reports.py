"""Build one Excel funder return per funder for a period, ready for review and sign-off."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import duckdb
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .config import Config

HEADER_FILL = PatternFill("solid", fgColor="D9EAF7")


def _style(ws) -> None:
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="top")
    for col in ws.columns:
        width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(max(width + 2, 10), 70)
    ws.freeze_panes = "A2"


def build_funder_returns(cfg: Config, period: str, run_id: str) -> list[Path]:
    con = duckdb.connect(str(cfg.path("warehouse")), read_only=True)
    out = cfg.path("reports")
    out.mkdir(parents=True, exist_ok=True)
    files = []
    try:
        funders = con.execute(
            "SELECT DISTINCT funder_code, funder_name FROM gold.funder_claim_summary "
            "WHERE period = ? ORDER BY 1", [period]).fetchall()
        recon = con.execute("SELECT * FROM gold.gl_reconciliation WHERE period = ?",
                            [period]).df()
        for code, name in funders:
            summary = con.execute("""
                SELECT clients_served, clients_eligible, total_days_attended, claim_amount
                FROM gold.funder_claim_summary WHERE funder_code = ? AND period = ?""",
                [code, period]).df()
            detail = con.execute("""
                SELECT client_id, programme, centre, days_attended, means_test_valid,
                       billed_subsidy, is_eligible, not_eligible_reason, claim_amount
                FROM gold.funder_claim_line WHERE funder_code = ? AND period = ?
                ORDER BY is_eligible, client_id""", [code, period]).df()
            exceptions = con.execute("""
                SELECT check_code, severity, client_id, invoice_id, detail, amount_impact
                FROM gold.exceptions
                WHERE period = ? AND (funder_code = ? OR funder_code IS NULL)
                ORDER BY CASE severity WHEN 'High' THEN 1 ELSE 2 END,
                         ABS(amount_impact) DESC NULLS LAST""", [period, code]).df()

            high = int((exceptions["severity"] == "High").sum()) if len(exceptions) else 0
            s = summary.iloc[0] if len(summary) else None
            cover = pd.DataFrame({
                "Item": ["Funder", "Period", "Clients served", "Clients eligible",
                         "Total days attended", "Claim amount (SGD)", "Open exceptions",
                         "High-severity exceptions", "Status", "Run ID", "Generated at",
                         "Prepared by", "Reviewed by", "Approved by"],
                "Value": [name, period,
                          int(s.clients_served) if s is not None else 0,
                          int(s.clients_eligible) if s is not None else 0,
                          int(s.total_days_attended) if s is not None else 0,
                          float(s.claim_amount) if s is not None else 0.0,
                          len(exceptions), high,
                          "DRAFT - resolve high-severity exceptions before submission"
                          if high else "Ready for review",
                          run_id, datetime.now().strftime("%Y-%m-%d %H:%M"),
                          "", "", ""],
            })

            path = out / f"{code}_{period}_funder_return.xlsx"
            with pd.ExcelWriter(path, engine="openpyxl") as xw:
                cover.to_excel(xw, sheet_name="Cover", index=False)
                detail.to_excel(xw, sheet_name="Claim detail", index=False)
                exceptions.to_excel(xw, sheet_name="Exceptions", index=False)
                recon.to_excel(xw, sheet_name="GL reconciliation", index=False)
                for ws in xw.book.worksheets:
                    _style(ws)
            files.append(path)
    finally:
        con.close()
    return files
