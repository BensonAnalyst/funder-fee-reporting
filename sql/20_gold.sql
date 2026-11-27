-- GOLD: business-ready tables for reports and Power BI.
CREATE SCHEMA IF NOT EXISTS gold;

-- One row per client per month: attendance, what was billed, and what should have been billed.
CREATE OR REPLACE TABLE gold.client_month AS
WITH att AS (
    SELECT
        client_id,
        strftime(attend_date, '%Y-%m')                AS period,
        COUNT(*) FILTER (WHERE status = 'P')          AS days_attended,
        COUNT(*)                                      AS days_scheduled
    FROM silver.attendance
    GROUP BY 1, 2
),
inv AS (
    SELECT
        client_id,
        period,
        COUNT(*)              AS invoice_count,
        SUM(gross_fee)        AS billed_gross,
        SUM(subsidy_amount)   AS billed_subsidy,
        SUM(net_fee)          AS billed_net
    FROM silver.invoices
    WHERE NOT is_duplicate
    GROUP BY 1, 2
),
base AS (
    SELECT
        COALESCE(a.client_id, i.client_id) AS client_id,
        COALESCE(a.period, i.period)       AS period,
        a.days_attended,
        a.days_scheduled,
        i.invoice_count,
        i.billed_gross,
        i.billed_subsidy,
        i.billed_net
    FROM att a
    FULL OUTER JOIN inv i
        ON a.client_id = i.client_id AND a.period = i.period
)
SELECT
    b.client_id,
    b.period,
    last_day(strptime(b.period || '-01', '%Y-%m-%d')::DATE)        AS period_end,
    c.programme,
    c.centre,
    p.funder_code,
    c.pchi,
    c.means_test_date,
    (c.means_test_date IS NOT NULL
        AND c.means_test_date + to_months(s.means_test_valid_months)
            >= last_day(strptime(b.period || '-01', '%Y-%m-%d')::DATE)) AS means_test_valid,
    c.exit_date,
    COALESCE(b.days_attended, 0)                                    AS days_attended,
    COALESCE(b.days_scheduled, 0)                                   AS days_scheduled,
    COALESCE(b.invoice_count, 0)                                    AS invoice_count,
    b.billed_gross,
    b.billed_subsidy,
    b.billed_net,
    p.gross_monthly_fee                                             AS expected_gross,
    t.subsidy_pct                                                   AS expected_subsidy_pct,
    ROUND(p.gross_monthly_fee * t.subsidy_pct, 2)                   AS expected_subsidy
FROM base b
LEFT JOIN silver.clients c   ON c.client_id = b.client_id
LEFT JOIN ref.programme p    ON p.programme = c.programme
LEFT JOIN ref.subsidy_tier t ON t.programme = c.programme
                            AND c.pchi >  t.min_pchi_exclusive
                            AND (t.max_pchi IS NULL OR c.pchi <= t.max_pchi)
CROSS JOIN ref.settings s;

-- One row per client per month per funder: is it claimable, and for how much?
CREATE OR REPLACE TABLE gold.funder_claim_line AS
SELECT
    cm.funder_code,
    f.funder_name,
    cm.period,
    cm.client_id,
    cm.programme,
    cm.centre,
    cm.days_attended,
    cm.means_test_valid,
    cm.billed_subsidy,
    CASE
        WHEN cm.invoice_count = 0                              THEN 'Not invoiced'
        WHEN cm.days_attended < s.min_attendance_days_for_claim THEN 'Attendance below minimum'
        WHEN NOT cm.means_test_valid                           THEN 'Means test missing or expired'
        WHEN cm.exit_date IS NOT NULL AND cm.exit_date < strptime(cm.period || '-01', '%Y-%m-%d')::DATE
                                                               THEN 'Client exited before period'
        ELSE NULL
    END AS not_eligible_reason
FROM gold.client_month cm
JOIN ref.funder f ON f.funder_code = cm.funder_code
CROSS JOIN ref.settings s;

ALTER TABLE gold.funder_claim_line ADD COLUMN is_eligible BOOLEAN;
ALTER TABLE gold.funder_claim_line ADD COLUMN claim_amount DECIMAL(12, 2);
UPDATE gold.funder_claim_line l
SET is_eligible  = (l.not_eligible_reason IS NULL),
    claim_amount = CASE
        WHEN l.not_eligible_reason IS NOT NULL THEN 0
        WHEN f.claim_basis = 'subsidy'         THEN COALESCE(l.billed_subsidy, 0)
        WHEN f.claim_basis = 'per_capita'      THEN f.per_capita_monthly
        ELSE 0
    END
FROM ref.funder f
WHERE f.funder_code = l.funder_code;

-- One row per funder per month: the numbers that go on the funder return.
CREATE OR REPLACE TABLE gold.funder_claim_summary AS
SELECT
    funder_code,
    funder_name,
    period,
    COUNT(DISTINCT client_id)                                   AS clients_served,
    COUNT(DISTINCT client_id) FILTER (WHERE is_eligible)        AS clients_eligible,
    SUM(days_attended)                                          AS total_days_attended,
    SUM(claim_amount)                                           AS claim_amount
FROM gold.funder_claim_line
GROUP BY 1, 2, 3;

-- Invoices vs general ledger, by month.
CREATE OR REPLACE TABLE gold.gl_reconciliation AS
WITH sub AS (
    SELECT period, SUM(gross_fee) AS invoiced_gross
    FROM silver.invoices
    GROUP BY 1
),
gl AS (
    SELECT period, SUM(amount) AS gl_revenue
    FROM silver.gl_revenue
    GROUP BY 1
)
SELECT
    COALESCE(sub.period, gl.period)                         AS period,
    COALESCE(sub.invoiced_gross, 0)                         AS invoiced_gross,
    COALESCE(gl.gl_revenue, 0)                              AS gl_revenue,
    COALESCE(gl.gl_revenue, 0) - COALESCE(sub.invoiced_gross, 0) AS variance,
    ABS(COALESCE(gl.gl_revenue, 0) - COALESCE(sub.invoiced_gross, 0))
        <= (SELECT gl_variance_tolerance FROM ref.settings) AS is_reconciled
FROM sub
FULL OUTER JOIN gl ON sub.period = gl.period;
