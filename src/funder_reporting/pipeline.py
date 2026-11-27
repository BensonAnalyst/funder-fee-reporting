"""Bronze -> silver -> gold in DuckDB, then export the gold tables for Power BI."""
from __future__ import annotations

from pathlib import Path

import duckdb

from .config import Config

RAW_TABLES = ["clients", "attendance", "invoices", "payments", "gl_revenue"]
SQL_STEPS = ["10_silver.sql", "20_gold.sql", "30_checks.sql"]
GOLD_TABLES = ["client_month", "funder_claim_line", "funder_claim_summary",
               "gl_reconciliation", "exceptions"]


def connect(cfg: Config) -> duckdb.DuckDBPyConnection:
    db = cfg.path("warehouse")
    db.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db))


def load_bronze(con: duckdb.DuckDBPyConnection, cfg: Config) -> dict[str, int]:
    """Load raw CSVs exactly as received (all text), stamped with source file and load time."""
    con.execute("CREATE SCHEMA IF NOT EXISTS bronze")
    counts = {}
    for name in RAW_TABLES:
        path = cfg.path("raw") / f"{name}.csv"
        if not path.exists():
            raise FileNotFoundError(f"Missing raw file: {path}")
        con.execute(f"""
            CREATE OR REPLACE TABLE bronze.{name} AS
            SELECT *, ? AS _source_file, now() AS _loaded_at
            FROM read_csv(?, all_varchar = true, header = true)
        """, [path.name, str(path)])
        counts[name] = con.execute(f"SELECT COUNT(*) FROM bronze.{name}").fetchone()[0]
    return counts


def load_reference(con: duckdb.DuckDBPyConnection, cfg: Config) -> None:
    """Turn the YAML rules into reference tables so the SQL stays rule-free."""
    con.execute("CREATE SCHEMA IF NOT EXISTS ref")
    con.execute("""CREATE OR REPLACE TABLE ref.programme
                   (programme VARCHAR, funder_code VARCHAR, gross_monthly_fee DECIMAL(12,2))""")
    con.execute("""CREATE OR REPLACE TABLE ref.subsidy_tier
                   (programme VARCHAR, tier INTEGER, min_pchi_exclusive DECIMAL(12,2),
                    max_pchi DECIMAL(12,2), subsidy_pct DECIMAL(6,4))""")
    for code, p in cfg.programmes.items():
        con.execute("INSERT INTO ref.programme VALUES (?, ?, ?)",
                    [code, p["funder"], p["gross_monthly_fee"]])
        lower = -1.0
        for i, t in enumerate(p["tiers"], start=1):
            con.execute("INSERT INTO ref.subsidy_tier VALUES (?, ?, ?, ?, ?)",
                        [code, i, lower, t["max_pchi"], t["subsidy_pct"]])
            lower = t["max_pchi"] if t["max_pchi"] is not None else lower

    con.execute("""CREATE OR REPLACE TABLE ref.funder
                   (funder_code VARCHAR, funder_name VARCHAR, claim_basis VARCHAR,
                    per_capita_monthly DECIMAL(12,2))""")
    for code, f in cfg.funders.items():
        con.execute("INSERT INTO ref.funder VALUES (?, ?, ?, ?)",
                    [code, f["name"], f["claim_basis"], f.get("per_capita_monthly")])

    c = cfg.settings["checks"]
    con.execute("""CREATE OR REPLACE TABLE ref.settings AS
                   SELECT ?::INTEGER AS means_test_valid_months,
                          ?::INTEGER AS min_attendance_days_for_claim,
                          ?::DECIMAL(12,2) AS gl_variance_tolerance""",
                [c["means_test_valid_months"], c["min_attendance_days_for_claim"],
                 c["gl_variance_tolerance"]])


def run_sql(con: duckdb.DuckDBPyConnection, cfg: Config) -> None:
    for step in SQL_STEPS:
        con.execute((cfg.root / "sql" / step).read_text(encoding="utf-8"))


def export_powerbi(con: duckdb.DuckDBPyConnection, cfg: Config) -> list[Path]:
    out = cfg.path("powerbi")
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for t in GOLD_TABLES:
        target = out / f"{t}.csv"
        con.execute(f"COPY gold.{t} TO '{target.as_posix()}' (HEADER, DELIMITER ',')")
        files.append(target)
    return files


def run(cfg: Config) -> dict:
    con = connect(cfg)
    try:
        bronze = load_bronze(con, cfg)
        load_reference(con, cfg)
        run_sql(con, cfg)
        gold = {t: con.execute(f"SELECT COUNT(*) FROM gold.{t}").fetchone()[0] for t in GOLD_TABLES}
        files = export_powerbi(con, cfg)
    finally:
        con.close()
    return {"bronze_rows": bronze, "gold_rows": gold, "powerbi_files": files}
