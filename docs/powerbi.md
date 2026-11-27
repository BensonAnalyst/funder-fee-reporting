# Power BI model

Load the CSVs from `output/powerbi/` (Get Data → Folder, or one Text/CSV source per table).
For a scheduled refresh, point a gateway at the same folder, or load from the DuckDB file
through its ODBC driver.

## Tables

| Table | Grain | Use |
| --- | --- | --- |
| `client_month` | client × month | Fact: attendance, billed vs expected fees and subsidy |
| `funder_claim_line` | client × month × funder | Fact: eligibility and claim amount |
| `funder_claim_summary` | funder × month | What goes on each return |
| `gl_reconciliation` | month | Invoices vs GL |
| `exceptions` | one per issue | Work queue for finance |

Add a `Period` dimension (one row per `YYYY-MM`) and a `Programme`/`Centre` dimension, and
relate them to the facts with single-direction filters.

## Measures

```DAX
Claim Amount = SUM ( funder_claim_line[claim_amount] )

Eligible Clients =
CALCULATE (
    DISTINCTCOUNT ( funder_claim_line[client_id] ),
    funder_claim_line[is_eligible] = TRUE ()
)

Eligibility Rate =
DIVIDE ( [Eligible Clients], DISTINCTCOUNT ( funder_claim_line[client_id] ) )

Subsidy Accuracy % =
VAR Checked =
    FILTER (
        client_month,
        NOT ISBLANK ( client_month[billed_subsidy] )
            && NOT ISBLANK ( client_month[expected_subsidy] )
    )
VAR Matched =
    FILTER ( Checked, ABS ( client_month[billed_subsidy] - client_month[expected_subsidy] ) <= 0.01 )
RETURN
    DIVIDE ( COUNTROWS ( Matched ), COUNTROWS ( Checked ) )

High Severity Exceptions =
CALCULATE ( COUNTROWS ( exceptions ), exceptions[severity] = "High" )

Exception SGD Impact = SUMX ( exceptions, ABS ( exceptions[amount_impact] ) )

Means Tests To Renew =
CALCULATE (
    DISTINCTCOUNT ( exceptions[client_id] ),
    exceptions[check_code] = "MEANS_TEST_EXPIRED"
)

GL Reconciled =
IF ( COUNTROWS ( FILTER ( gl_reconciliation, NOT gl_reconciliation[is_reconciled] ) ) = 0,
     "Reconciled", "Variance" )
```

## Suggested pages

1. **Month-end status** (for the Finance Director): claim per funder, eligibility rate, GL
   reconciled yes/no, high-severity exceptions, and whether each return is ready to submit.
2. **Exceptions work queue** (for the finance team): table sorted by SGD impact, sliced by
   check, centre and programme.
3. **Means test renewals** (for social workers and centre heads): clients whose means test
   has expired or is about to, by centre.
4. **Trends** (for management): claims, attendance and subsidy accuracy by month.
