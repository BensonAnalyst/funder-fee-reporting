-- Customer invoices with the subsidy split.
-- custbody_service_period, custbody_programme and custbody_subsidy_amount are
-- placeholders: replace them with the custom body fields your NetSuite account uses.
SELECT
    t.id                         AS invoice_id,
    t.tranid                     AS tran_id,
    c.entityid                   AS client_id,
    t.custbody_service_period    AS period,
    t.custbody_programme         AS programme,
    t.foreigntotal + NVL(t.custbody_subsidy_amount, 0) AS gross_fee,
    NVL(t.custbody_subsidy_amount, 0)                  AS subsidy_amount,
    t.foreigntotal               AS net_fee,
    BUILTIN.DF(t.status)         AS status
FROM transaction t
JOIN customer c ON c.id = t.entity
WHERE t.type = 'CustInvc'
  AND t.trandate >= ADD_MONTHS(SYSDATE, -18)
