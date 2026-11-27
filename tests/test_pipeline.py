"""End-to-end test: every planted error in the sample data must be caught."""
import shutil
from pathlib import Path

import duckdb
import pytest

from funder_reporting import pipeline, reports, sample_data
from funder_reporting.config import ROOT, expected_subsidy, load_config, subsidy_pct


@pytest.fixture(scope="module")
def cfg(tmp_path_factory):
    root = tmp_path_factory.mktemp("repo")
    shutil.copytree(ROOT / "config", root / "config")
    shutil.copytree(ROOT / "sql", root / "sql")
    c = load_config(root)
    sample_data.generate(c)
    pipeline.run(c)
    return c


@pytest.fixture(scope="module")
def con(cfg):
    c = duckdb.connect(str(cfg.path("warehouse")), read_only=True)
    yield c
    c.close()


def codes(con, period=None):
    sql = "SELECT DISTINCT check_code FROM gold.exceptions"
    if period:
        return {r[0] for r in con.execute(sql + " WHERE period = ?", [period]).fetchall()}
    return {r[0] for r in con.execute(sql).fetchall()}


def test_subsidy_tiers_inclusive_upper_bound():
    prog = load_config().programmes["DAY_ACTIVITY"]
    assert subsidy_pct(prog, 1500) == 0.90
    assert subsidy_pct(prog, 1500.01) == 0.75
    assert subsidy_pct(prog, 99999) == 0.0
    assert subsidy_pct(prog, None) is None
    assert expected_subsidy(prog, 1000) == 1350.00


def test_sql_matches_python_subsidy_rule(cfg, con):
    rows = con.execute("""SELECT programme, pchi, expected_subsidy FROM gold.client_month
                          WHERE pchi IS NOT NULL""").fetchall()
    assert rows
    for programme, pchi, exp in rows:
        assert float(exp) == expected_subsidy(cfg.programmes[programme], float(pchi))


def test_all_planted_errors_are_caught(con):
    assert codes(con) == {
        "SUBSIDY_MISMATCH", "MEANS_TEST_EXPIRED", "MISSING_PCHI", "DUPLICATE_INVOICE",
        "ATTENDED_NOT_BILLED", "BILLED_NO_ATTENDANCE", "NET_FEE_ARITHMETIC", "GL_VARIANCE",
    }


def test_gl_variance_only_in_september(con):
    bad = con.execute("SELECT period, variance FROM gold.gl_reconciliation "
                      "WHERE NOT is_reconciled").fetchall()
    assert [(p, float(v)) for p, v in bad] == [("2026-09", -350.0)]


def test_duplicates_excluded_from_claims(con):
    n = con.execute("""SELECT MAX(invoice_count) FROM gold.client_month""").fetchone()[0]
    assert n == 1


def test_ineligible_lines_claim_nothing(con):
    total = con.execute("""SELECT COALESCE(SUM(claim_amount), 0) FROM gold.funder_claim_line
                           WHERE NOT is_eligible""").fetchone()[0]
    assert float(total) == 0.0


def test_funder_returns_written(cfg):
    files = reports.build_funder_returns(cfg, "2026-10", "test-run")
    assert {Path(f).name for f in files} == {
        "FUNDER_A_2026-10_funder_return.xlsx", "FUNDER_B_2026-10_funder_return.xlsx"}
