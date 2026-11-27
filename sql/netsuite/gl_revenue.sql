-- Fee revenue posted to the general ledger, by accounting period.
-- Replace '4100' with your fee revenue account number(s).
SELECT
    TO_CHAR(ap.startdate, 'YYYY-MM') AS period,
    a.acctnumber                     AS account,
    SUM(tal.credit) - SUM(NVL(tal.debit, 0)) AS amount
FROM transactionaccountingline tal
JOIN transaction t     ON t.id = tal.transaction
JOIN account a         ON a.id = tal.account
JOIN accountingperiod ap ON ap.id = t.postingperiod
WHERE a.acctnumber IN ('4100')
  AND tal.posting = 'T'
GROUP BY TO_CHAR(ap.startdate, 'YYYY-MM'), a.acctnumber
