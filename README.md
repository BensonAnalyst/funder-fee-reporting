# Funder & Fee Reporting Automation

Turns NetSuite invoices, the general ledger and client attendance into **checked, audit-ready
funder returns**, plus clean tables for Power BI.

Built for social service organisations that bill means-tested fees and claim funding per
client per month. It ships with **synthetic data only**: no real client or finance records.

> **No AI needed for this part.** This is the data foundation that later AI use cases depend on:
> one trusted source of truth, automatic checks, and an audit trail.

---

## The problem

| Today (manual) | With this pipeline |
| --- | --- |
| Finance exports NetSuite and attendance into spreadsheets and reconciles them by hand | One command pulls, joins and checks everything |
| Subsidy errors and expired means tests found late, often at audit | 8 checks run every time and list each exception with its SGD impact |
| Funder return rebuilt from scratch each month | Excel return generated per funder, with sign-off fields |
| Hard to show auditors how a number was produced | Every run logs input and output file hashes, row counts and exceptions |

See [docs/before_after.md](docs/before_after.md) for the ROI template.

## How it works

```mermaid
flowchart LR
    NS[NetSuite<br/>invoices, payments, GL] -->|SuiteQL, read-only token| RAW
    CMS[Case management<br/>clients, attendance] -->|CSV export| RAW
    RAW[data/raw<br/>CSV] --> B[Bronze<br/>as received]
    B --> S[Silver<br/>typed, de-duplicated]
    S --> G[Gold<br/>client month, claims,<br/>reconciliation]
    G --> C{8 checks}
    C --> X[Exceptions list]
    G --> R[Excel funder returns<br/>per funder, per month]
    G --> P[Power BI tables]
    R & P & X --> A[Audit manifest<br/>hashes, counts, run ID]
```

All rules live in YAML (`config/`), not in code, so finance can update fees, income bands and
funder claim rules without a developer.

## Quick start

```bash
pip install -e ".[dev]"
funder-report sample                    # synthetic data with known errors planted
funder-report run --period 2026-10      # warehouse + checks + returns + audit log
pytest -q                               # proves every planted error is caught
```

Outputs:

- `output/reports/<FUNDER>_<period>_funder_return.xlsx`: Cover (totals, status, sign-off), Claim detail, Exceptions, GL reconciliation
- `output/powerbi/*.csv`: gold tables for the dashboard (see [docs/powerbi.md](docs/powerbi.md))
- `output/audit/run_<id>.json`: audit manifest
- `data/warehouse.duckdb`: the full warehouse, including `audit.run_log`

## The checks

| Check | Severity | What it catches |
| --- | --- | --- |
| `SUBSIDY_MISMATCH` | High | Billed subsidy differs from the rate for the client's income band |
| `DUPLICATE_INVOICE` | High | Two invoices for the same client and month |
| `ATTENDED_NOT_BILLED` | High | Client attended but no invoice was raised (lost revenue) |
| `BILLED_NO_ATTENDANCE` | High | Invoiced with no attendance, e.g. after the client left |
| `GL_VARIANCE` | High | Invoice total doesn't match fee revenue in the GL |
| `MEANS_TEST_EXPIRED` | Medium | Subsidy given on an out-of-date means test |
| `MISSING_PCHI` | Medium | No household income on record, so the subsidy can't be verified |
| `NET_FEE_ARITHMETIC` | Medium | Gross minus subsidy doesn't equal net |

A funder return is marked **DRAFT** until all high-severity exceptions are resolved.

## Connecting to NetSuite

1. In NetSuite, create an integration record and a token for a **read-only role** limited to
   transactions, customers and accounts.
2. Set `NS_ACCOUNT_ID`, `NS_CONSUMER_KEY`, `NS_CONSUMER_SECRET`, `NS_TOKEN_ID`, `NS_TOKEN_SECRET`
   as environment variables or in a secrets manager. Never put them in this repo.
3. Edit `sql/netsuite/*.sql` to use your custom field names and revenue account.
4. Set `source: netsuite` in `config/settings.yaml`, then:

```bash
funder-report extract
funder-report run --period 2026-10
```

Clients and attendance usually come from the case-management system: drop its exports into
`data/raw/clients.csv` and `data/raw/attendance.csv`.

## Data protection

- Client IDs only: no names, NRIC numbers or addresses are needed.
- `data/` and `output/` are git-ignored.
- NetSuite access is read-only; credentials come from the environment.
- Funder detail sheets show only what the funder needs.

## Project layout

```
config/            settings, subsidy tiers, funders (YAML; values are examples)
sql/               10_silver, 20_gold, 30_checks, and netsuite/ SuiteQL extracts
src/funder_reporting/
    sample_data.py synthetic data with planted errors
    netsuite.py    SuiteQL client (token-based auth, pagination)
    pipeline.py    bronze -> silver -> gold in DuckDB, Power BI export
    reports.py     Excel funder returns
    audit.py       run manifest and run log
    cli.py         funder-report command
tests/             end-to-end tests
docs/              Power BI model and before/after ROI template
```

## Scaling up

DuckDB runs on a laptop or a small VM and is enough for thousands of clients. If the
organisation later moves to Microsoft Fabric or Databricks, the SQL in `sql/` ports almost
unchanged into lakehouse notebooks, and the checks and YAML rules carry over.
