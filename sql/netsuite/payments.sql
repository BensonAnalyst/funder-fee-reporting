-- Customer payments applied to invoices.
SELECT
    p.id                 AS payment_id,
    tl.createdfrom       AS invoice_id,
    p.trandate           AS payment_date,
    ABS(tl.foreignamount) AS amount
FROM transaction p
JOIN transactionline tl ON tl.transaction = p.id
WHERE p.type = 'CustPymt'
  AND tl.mainline = 'F'
  AND p.trandate >= ADD_MONTHS(SYSDATE, -18)
