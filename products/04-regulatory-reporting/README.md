# 4. Regulatory reporting factory

Builds regulatory reports from the firm's own records with lineage for every field, then proves each report is
complete, accurate and on time. The factory replays last quarter's UK transaction reporting as it actually ran, with
eight planted data and configuration defects, and measures which control finds each defect and how quickly. Then it
works out the back-reporting and drafts the errors and omissions notification for a compliance officer to review. A
second report, the quarterly Form 13F, gets the same treatment.

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Reconciliation in shadow on last quarter, then the controls go live one by one |
| [User guide](user-guide.md) | Regulatory reporting analysts and compliance officers |
| [Training deck](training-deck.md) | A 30-minute session |

## How the replay works

Two derivations run side by side over the same fills:

- **Expected**: the rules applied correctly to the golden sources (the fund master and its LEIs, the regulator's
  instrument reference data, the order management system, the UK calendar).
- **As run**: the production pipeline as it behaved last quarter, with the defects listed in the results below: a
  wrong LEI in the fund master, a dropped short-selling flag, a re-run batch, a broken venue mapping, a scope table
  missing three issuers, local times labelled UTC, a lapsed LEI, and a scheduler on the wrong calendar.

The as-run reports go through the firm's own validation and the regulator's gateway, which were the only two
controls the firm had. Reports that fail are repaired and resent; the replay records when each report was finally
accepted. The factory then adds five controls:

| Control | What it checks | When |
| --- | --- | --- |
| C3 Completeness reconciliation | Every reportable execution has exactly one accepted report | Two working days after the trade |
| C4 Accuracy reconciliation | Each accepted report's fields equal the golden sources | Two working days after the trade |
| C5 Distribution monitors | Report counts against executions, short sales flagged against the order system, the off-venue share, execution times inside venue hours | With each batch; no golden source needed |
| C6 Timeliness | First acceptance by 23:59 on the next UK working day | The working day after the deadline |
| C7 LEI renewal watch | The reporting entity's LEI renewal falls due within 30 days | Every working day |

A control finds a defect when it raises the kind of finding that defect produces on a record the defect touched. So
the timeliness check is not credited with a wrong venue code just because the two share a trade date.

## Results

<!-- BEGIN reporting-summary -->
Example Capital (UK) LLP (synthetic) had 2,425 reportable executions in UK and EU shares for funds EOF, GEF, QNT over 86 trading days (2026-07-01 to 2026-10-30). As the quarter ran, the pipeline produced 2,158 reports and the gateway accepted 2,158 in the end. The gateway rejected 100 for G-LEI-EXEC; the firm's own validation held 84 for V-CAPACITY. 267 executions were reported late and 290 were never reported.
<!-- END reporting-summary -->

<!-- BEGIN reporting-defects -->
The two controls the firm had found 2 of the 8 planted defects; with the factory's five added, 8 of 8 were found.

| Defect | What went wrong | Period | Executions affected | Found by (first date) | Days to first detection | Existing controls found it |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | EOF's LEI replaced by the reporting entity's own LEI in the fund master | 2026-08-03 to 2026-08-14 | 84 | C1 2026-08-04, C3 2026-08-05, C6 2026-08-05 | 1 | yes |
| D2 | Short sales mapped to plain sales: the short-selling flag was dropped | 2026-09-01 to 2026-09-30 | 18 | C5 2026-09-02, C4 2026-09-03 | 1 | no |
| D3 | The batch for 20 August re-ran with new transaction references | 2026-08-20 | 23 | C5 2026-08-21, C3 2026-08-24 | 1 | no |
| D4 | UK venue mapped to off-venue (XOFF) after a venue table change | 2026-10-05 to 2026-10-16 | 155 | C5 2026-10-06, C4 2026-10-07 | 1 | no |
| D5 | Three EU-listed issuers missing from the scope table since a June data load | 2026-07-01 to 2026-10-30 | 290 | C3 2026-07-03 | 2 | no |
| D6 | Execution times written in local time but labelled UTC | 2026-07-20 to 2026-07-31 | 249 | C5 2026-07-21, C4 2026-07-22 | 1 | no |
| D7 | The reporting entity's LEI lapsed: renewal missed | 2026-09-14 to 2026-09-17 | 100 | C7 2026-08-17, C2 2026-09-14, C3 2026-09-15, C6 2026-09-15 | -28 (before it began) | yes |
| D8 | Submission dates computed on the US federal calendar instead of the UK one | 2026-07-01 to 2026-10-30 | 90 | C3 2026-07-06, C6 2026-07-06 | 5 | no |

**C1** Firm's own validation before sending (existing) · **C2** Regulator gateway validation (existing) · **C3** Completeness reconciliation (T+2) · **C4** Accuracy reconciliation (T+2) · **C5** Distribution monitors · **C6** Timeliness check (UK calendar) · **C7** LEI renewal watch (30 days)
<!-- END reporting-defects -->

A negative number of days means a control raised the problem before it happened: the LEI renewal watch looks 30 days
ahead.

### Back-reporting and notification

<!-- BEGIN reporting-remediation -->
| Defect | Cancellations | New reports | Errors and omissions notification | What it covers |
| --- | --- | --- | --- | --- |
| D1 | 0 | 0 | yes | 84 reports over 10 working days from 2026-08-03: late reports, already corrected |
| D2 | 18 | 18 | yes | 18 reports over 22 working days from 2026-09-01: cancel and resubmit |
| D3 | 23 | 0 | yes | 23 reports over 1 working day from 2026-08-20: cancel duplicates |
| D4 | 155 | 155 | yes | 155 reports over 10 working days from 2026-10-05: cancel and resubmit |
| D5 | 0 | 290 | yes | 290 reports over 87 working days from 2026-07-01: submit the missing reports |
| D6 | 249 | 249 | yes | 249 reports over 10 working days from 2026-07-20: cancel and resubmit |
| D7 | 0 | 0 | yes | 100 reports over 4 working days from 2026-09-14: late reports, already corrected |
| D8 | 0 | 0 | yes | 90 reports over 87 working days from 2026-07-01: late reports, already corrected |

The draft notice for D4, which a compliance officer reviews before anything is sent:

```text
DRAFT - errors and omissions notification - not sent
Firm: Example Capital (UK) LLP
Issue: UK venue mapped to off-venue (XOFF) after a venue table change
Period: 2026-10-05 to 2026-10-16
Transaction reports affected: 155
Remediation: 155 cancellations and 155 new reports
Prepared: 2026-11-02 (requires compliance officer approval)
```
<!-- END reporting-remediation -->

The FCA expects a firm to submit an errors and omissions notification for any error or omission it finds in its
transaction reports, including reports it never sent. The notification says when the problem started and how many
reports it affected. Reports that were late but are now correct need no back-reporting, but they still need the
notification. The platform drafts each notification and never sends one.

### Form 13F

<!-- BEGIN thirteenf -->
Quarter ended 2026-09-30, due 2026-11-16. The adviser must file: its 13(f) securities reached $10.16bn at a month-end, against the $100m threshold. The book of record gives 60 lines worth $10,160,722,059; the production job produced 58 lines worth $9,893,207,637, 2.633% less. Schema validation (K1) raised 0 findings, reconciliation with the book (K2) 17, and the price reasonableness check (K3) 3.

| Defect | What went wrong | Lines affected | Found by |
| --- | --- | --- | --- |
| F1 | Two US issuers missing the 13(f) flag in the security master | 2 | K2 |
| F2 | ADR values loaded in thousands of dollars, the convention before 2023 | 3 | K2, K3 |
| F3 | Short positions in one fund netted against long positions in another | 6 | K2 |
<!-- END thirteenf -->

Schema validation of the kind a filing system runs finds nothing wrong with any of the three defects: every line is
well formed. Only reconciliation with the book of record (K2) finds all three. The price check (K3) needs no book of
record and still catches the values loaded in thousands.

## Simplifications

- Transaction reports carry a subset of the real fields: parties, instrument, quantity, price, currency, venue,
  time, short-selling indicator, decision maker and executor. The current UK regime has 65 fields; the FCA's new
  rules (PS26/15) cut them to 52 from 3 April 2028.
- The firm executes every order as agent for its funds (`AOTC`), so a fund is always the buyer or the seller and the
  firm never is. History fills at the closing auction, so execution times are the venue's close.
- The regulator's instrument reference data here is synthetic. Shares that trade only on EU venues are still in
  scope, as they are under the current regime. Under PS26/15 they leave scope on 3 April 2028. That change is not
  implemented yet, and the [change radar](../05-regulatory-change-radar/README.md) shows it as open.
- Form 13F covers US-listed shares and ADRs. Options and convertibles on the SEC's list are left out, the ISIN stands
  in for the CUSIP, and voting authority is not reported.
- Regulatory sources and what is paraphrased: [docs/regulatory-sources.md](../../docs/regulatory-sources.md).
  Not legal advice.

## Code

`src/icp/reporting/`: `identifiers.py` (LEIs with ISO 7064 check digits, LEI registry, venue codes, instrument
reference data), `transactions.py` (expected and as-run derivations, validation, gateway, deadlines), `factory.py`
(the quarter, controls, attribution, remediation, notification drafts), `thirteenf.py`. API: `GET /reporting/defects`
and `GET /reporting/notifications/{defect}`. Tests: `tests/test_reporting.py`.
