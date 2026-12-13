# PA4 Section 3.2 — Decision Tables Work Summary

**Member:** 24127295  
**Project:** SplitNest — The Artisans  
**Assigned section:** 3.2 Decision Tables

## Work completed at the test-design level

- Reviewed the PA1 test-planning gate, PA2 functional requirements, business rules and use cases, PA3 service and data specifications, and the current PA4 test plan and test cases.
- Drafted a revised Decision Tables section and requested an independent review using Claude.
- Evaluated the review findings against the project documents. Removed the partial-payment input condition because the PA3 repayment-reporting operation does not accept a separate amount. Clarified membership permissions, repayment states, and historical membership and repayment records.
- Preserved the team's five original decision tables and 20 original rules. Added seven rules to the existing tables and two new tables for expense modification and repayment reporting.

## Integrated Section 3.2

| Table | Topic | Original rules | Added rules | Total |
|---|---|---:|---:|---:|
| 3.2.1 | Organizer access to invitation link and QR code | 3 | 0 | 3 |
| 3.2.2 | Join group using invitation | 5 | 2 | 7 |
| 3.2.3 | Create repayment obligations from expense shares | 2 | 0 | 2 |
| 3.2.4 | Decide a repayment report | 5 | 2 | 7 |
| 3.2.5 | Leave or remove a group member | 5 | 3 | 8 |
| 3.2.6 | Edit or delete an expense | 0 | 6 | 6 |
| 3.2.7 | Report full repayment of an obligation | 0 | 4 | 4 |
| **Total** | | **20** | **17** | **37** |

## Decisions and verification

- Used the PA3 design where it differed from earlier requirements, while retaining the existing PA4 scope.
- Preserved zero-valued non-payer shares and corresponding obligations according to PA3; retained the requirement for at least one non-payer participant as stated in PA3 Section 8 and PA4 Section 3.1.
- Distinguished expense creators from payers and creditors; retained the expense lock after any repayment report, including a rejected report.
- Retained new MembershipIDs for rejoining members, the distinction between Pending reports and Pending Confirmation obligations, and the full-amount repayment-reporting interface.
- Simplified explanatory paragraphs, retained requirement references, and removed forced page breaks so Section 3.2 flows continuously within the report.
- Reviewed the integrated Section 3.2 against the current PA4 report and identified related Test Case and traceability follow-ups for the team.

## Scope and related evidence

This is documentation and test-design evidence, not a test execution report. It does not claim that application tests, concurrency tests, or database operations were successfully executed.

The existing `DecisionTable.docx` in this directory is retained without modification. The integrated decision tables are maintained in the team's PA4 report. See the [personal AI usage record](../../../docs/ai-usage/PA4/24127295.md).
