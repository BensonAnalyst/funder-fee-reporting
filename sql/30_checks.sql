-- CHECKS: every issue a finance reviewer would otherwise find by hand.
-- Each row is one exception with its money impact, so the team fixes the biggest first.
CREATE OR REPLACE TABLE gold.exceptions AS

SELECT 'SUBSIDY_MISMATCH' AS check_code, 'High' AS severity, period, client_id, funder_code,
       NULL AS invoice_id,
       'Billed subsidy ' || billed_subsidy || ' vs expected ' || expected_subsidy
           || ' for PCHI ' || pchi AS detail,
       billed_subsidy - expected_subsidy AS amount_impact
FROM gold.client_month
WHERE invoice_count > 0 AND pchi IS NOT NULL AND expected_subsidy IS NOT NULL
  AND ABS(billed_subsidy - expected_subsidy) > 0.01

UNION ALL
SELECT 'MEANS_TEST_EXPIRED', 'Medium', period, client_id, funder_code, NULL,
       'Means test dated ' || means_test_date || ' is past its validity at ' || period_end,
       billed_subsidy
FROM gold.client_month
WHERE invoice_count > 0 AND means_test_date IS NOT NULL AND NOT means_test_valid
  AND billed_subsidy > 0

UNION ALL
SELECT 'MISSING_PCHI', 'Medium', period, client_id, funder_code, NULL,
       'No household income on record, so the subsidy cannot be verified',
       billed_subsidy
FROM gold.client_month
WHERE invoice_count > 0 AND pchi IS NULL

UNION ALL
SELECT 'DUPLICATE_INVOICE', 'High', i.period, i.client_id, c.funder_code, i.invoice_id,
       'Second invoice ' || i.tran_id || ' for the same client and month',
       i.gross_fee
FROM silver.invoices i
LEFT JOIN (SELECT DISTINCT client_id, period, funder_code FROM gold.client_month) c
       ON c.client_id = i.client_id AND c.period = i.period
WHERE i.is_duplicate

UNION ALL
SELECT 'ATTENDED_NOT_BILLED', 'High', period, client_id, funder_code, NULL,
       days_attended || ' days attended but no invoice raised',
       -expected_gross
FROM gold.client_month
WHERE days_attended > 0 AND invoice_count = 0

UNION ALL
SELECT 'BILLED_NO_ATTENDANCE', 'High', period, client_id, funder_code, NULL,
       'Invoiced with no attendance recorded' ||
           CASE WHEN exit_date IS NOT NULL THEN ' (exit date ' || exit_date || ')' ELSE '' END,
       billed_gross
FROM gold.client_month
WHERE invoice_count > 0 AND days_attended = 0

UNION ALL
SELECT 'NET_FEE_ARITHMETIC', 'Medium', period, client_id, NULL, invoice_id,
       'Gross ' || gross_fee || ' minus subsidy ' || subsidy_amount || ' does not equal net ' || net_fee,
       net_fee - (gross_fee - subsidy_amount)
FROM silver.invoices
WHERE ABS(gross_fee - subsidy_amount - net_fee) > 0.01

UNION ALL
SELECT 'GL_VARIANCE', 'High', period, NULL, NULL, NULL,
       'GL fee revenue ' || gl_revenue || ' vs invoices ' || invoiced_gross,
       variance
FROM gold.gl_reconciliation
WHERE NOT is_reconciled;
