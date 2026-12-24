# MI/BI and master data strategy (proposal)

## Roadmap
1. **Foundation:** agree KPI definitions, load the four extracts into the star schema, publish data-quality results.
2. **Reporting:** Power BI executive page and project drill-through, row-level security by region.
3. **Forward look:** forecast cost and handover dates from phase slip.

## Master data
| Domain | Golden key | Owner (proposed) | Rule |
|---|---|---|---|
| Contractor | contractor_key | Procurement | Trim, lower-case, drop legal suffix; new names reviewed before use |
| Branch | branch_code | Corporate real estate | Issued once, never reused |
| Project | project_id | PMO | Required on every invoice and change order; orphans quarantined |
