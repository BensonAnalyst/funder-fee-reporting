# Before vs After: ROI template

Fill in the **Before** column from a short time study with the finance team (track one month
close), then measure the **After** column after three months of running the pipeline.
The figures in the example column are **illustrative only**: replace them with measured ones.

## Current state vs future state

| Measure | Before (measured) | After (target) | Example only |
| --- | --- | --- | --- |
| Staff hours to prepare all funder returns per month | | | 40 → 8 |
| Working days from month end to returns submitted | | | 10 → 3 |
| Manual reconciliation hours per month | | | 16 → 2 |
| Subsidy errors found before submission (not at audit) | | | few → all flagged |
| Revenue missed from attendance not billed (SGD/month) | | | unknown → listed |
| Expired means tests found before billing | | | at audit → monthly list |
| Audit queries on funder figures per year | | | |

## Value

Split savings into two kinds, and never add them together as cash:

1. **Cash**: revenue recovered (attendance not billed), over-claims avoided (repayment risk),
   overtime or temporary staff no longer needed at month end.
2. **Capacity**: staff hours freed. Value = hours × loaded hourly cost, but say what the hours
   go to instead (e.g. analysis, grant applications, faster family queries). It is not a cash
   saving unless headcount or overtime changes.

```
Capacity value per year = hours saved per month × 12 × loaded hourly cost
Example only:  32 h × 12 × SGD 45 = SGD 17,280 of finance time redeployed
```

## Cost

| Item | One-off | Yearly |
| --- | --- | --- |
| Build and test (internal or contractor days) | | |
| NetSuite integration setup (token, role, custom fields) | | |
| Hosting (a small VM or existing server; DuckDB is free) | | |
| Power BI licences (if not already held) | | |
| Support and rule updates | | |

**Payback (months) = one-off cost ÷ (monthly cash savings + any overtime avoided)**

## Guardrail measures

Don't accept the gain if these get worse:

- Number of corrected or resubmitted funder returns
- Audit findings on fees or subsidies
- Caregiver complaints about billing
