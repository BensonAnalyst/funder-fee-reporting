-- SILVER: typed, trimmed and de-duplicated copies of the bronze (raw) tables.
CREATE SCHEMA IF NOT EXISTS silver;

CREATE OR REPLACE TABLE silver.clients AS
SELECT
    TRIM(client_id)                          AS client_id,
    UPPER(TRIM(programme))                   AS programme,
    TRIM(centre)                             AS centre,
    TRY_CAST(NULLIF(TRIM(pchi), '') AS DECIMAL(12, 2)) AS pchi,
    TRY_CAST(NULLIF(means_test_date, '') AS DATE)      AS means_test_date,
    TRY_CAST(NULLIF(enrol_date, '') AS DATE)           AS enrol_date,
    TRY_CAST(NULLIF(exit_date, '') AS DATE)            AS exit_date
FROM bronze.clients;

CREATE OR REPLACE TABLE silver.attendance AS
SELECT DISTINCT
    TRIM(client_id)                    AS client_id,
    TRY_CAST(attend_date AS DATE)      AS attend_date,
    UPPER(TRIM(status))                AS status          -- P = present, A = absent
FROM bronze.attendance;

-- Keep every invoice, but flag the 2nd+ invoice for the same client and month.
CREATE OR REPLACE TABLE silver.invoices AS
SELECT
    *,
    ROW_NUMBER() OVER (PARTITION BY client_id, period ORDER BY tran_id) > 1 AS is_duplicate
FROM (
    SELECT
        TRIM(invoice_id)                         AS invoice_id,
        TRIM(tran_id)                            AS tran_id,
        TRIM(client_id)                          AS client_id,
        TRIM(period)                             AS period,
        TRY_CAST(gross_fee AS DECIMAL(12, 2))    AS gross_fee,
        TRY_CAST(subsidy_amount AS DECIMAL(12, 2)) AS subsidy_amount,
        TRY_CAST(net_fee AS DECIMAL(12, 2))      AS net_fee,
        TRIM(status)                             AS status
    FROM bronze.invoices
    WHERE COALESCE(TRIM(status), '') <> 'Voided'
);

CREATE OR REPLACE TABLE silver.payments AS
SELECT
    TRIM(payment_id)                       AS payment_id,
    TRIM(invoice_id)                       AS invoice_id,
    TRY_CAST(payment_date AS DATE)         AS payment_date,
    TRY_CAST(amount AS DECIMAL(12, 2))     AS amount
FROM bronze.payments;

CREATE OR REPLACE TABLE silver.gl_revenue AS
SELECT
    TRIM(period)                           AS period,
    TRIM(account)                          AS account,
    TRY_CAST(amount AS DECIMAL(14, 2))     AS amount
FROM bronze.gl_revenue;
