"""Command line: `funder-report sample`, `funder-report extract`, `funder-report run --period 2026-10`."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone

import duckdb

from . import audit, pipeline, reports, sample_data
from .config import load_config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="funder-report")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sample", help="generate synthetic demo data in data/raw")
    sub.add_parser("extract", help="pull invoices, payments and GL from NetSuite")
    run_p = sub.add_parser("run", help="build the warehouse, run checks, write funder returns")
    run_p.add_argument("--period", required=True, help="reporting month, e.g. 2026-10")
    args = parser.parse_args(argv)

    cfg = load_config()

    if args.cmd == "sample":
        counts = sample_data.generate(cfg)
        print("Sample data written to data/raw:", counts)
        return

    if args.cmd == "extract":
        from . import netsuite
        print("Extracted from NetSuite:", netsuite.extract(cfg))
        return

    started = datetime.now(timezone.utc)
    run_id = audit.new_run_id()
    result = pipeline.run(cfg)
    files = reports.build_funder_returns(cfg, args.period, run_id)
    manifest = audit.write_manifest(cfg, run_id, args.period, started, result, files)

    con = duckdb.connect(str(cfg.path("warehouse")), read_only=True)
    try:
        print(f"\nRun {run_id} for {args.period}")
        print("\nFunder claims:")
        print(con.execute("""SELECT funder_code, clients_served, clients_eligible, claim_amount
                             FROM gold.funder_claim_summary WHERE period = ?
                             ORDER BY 1""", [args.period]).df().to_string(index=False))
        print("\nExceptions to resolve:")
        print(con.execute("""SELECT check_code, severity, COUNT(*) AS n,
                                    ROUND(SUM(amount_impact), 2) AS sgd_impact
                             FROM gold.exceptions WHERE period = ?
                             GROUP BY 1, 2 ORDER BY 2, 3 DESC""",
                          [args.period]).df().to_string(index=False))
    finally:
        con.close()
    print("\nFunder returns:", *[str(f.relative_to(cfg.root)) for f in files], sep="\n  ")
    print("Power BI tables: output/powerbi/")
    print("Audit manifest:", manifest.relative_to(cfg.root))


if __name__ == "__main__":
    main()
