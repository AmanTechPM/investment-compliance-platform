# PRD: Regulatory reporting factory

| | |
| --- | --- |
| Product | Regulatory reports built with field-level lineage, with automated evidence of completeness, accuracy and timeliness |
| Owner | Product manager, compliance technology |
| Stakeholders | Head of regulatory reporting; reporting analysts; compliance officers; operations; data engineering; internal audit |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

A reporting process that finds its own errors before the regulator does. Each report is derived from named golden
sources, and every field can be traced back to the order or reference record it came from. On top of that sit
controls that compare what was sent with what should have been sent: completeness and accuracy reconciliation two
working days after the trade, distribution monitors on each batch, a timeliness check on the right calendar, and a
watch on identifier renewals. When something is found, the factory works out the back-reporting and drafts the
notification to the regulator for a compliance officer to approve.

The first release covers UK transaction reports and the US Form 13F holdings report. The same pattern applies to
short-position reports, large-trader reports and fund reporting.

## 2. Problem

1. **The only controls check format, not substance.** Today a report is checked by the firm's validation and by the
   regulator's gateway. Both check that a report is well formed. Neither notices a report that was never sent, a
   field that is valid but wrong, or a batch sent twice under new references.
2. **Errors are found months later.** A scope table that drops three issuers, or a venue code mapped to "off venue",
   produces reports that pass every check. They are found by a regulator's data-quality query or an audit, and
   back-reporting then covers months.
3. **Errors are expensive to fix.** Every wrong report must be cancelled and resubmitted, and the regulator must be
   told. The FCA has fined firms over incomplete and inaccurate transaction reporting, and its notices describe
   errors that ran for years before anyone found them.
4. **Identifiers and calendars fail quietly.** A lapsed LEI makes the regulator reject every report until it is
   renewed. A scheduler on the wrong holiday calendar makes a batch late about once a month, with no error raised.
5. **Nobody can show lineage.** Asked why a field holds a value, the team rebuilds the answer from logs.

## 3. Users and jobs

| User | Job to be done |
| --- | --- |
| Regulatory reporting analyst | Know each morning which reports are missing, wrong or late, and why; fix and back-report |
| Head of regulatory reporting | Evidence that reporting is complete and accurate; trend of breaks; root causes closed |
| Compliance officer | Decide on and approve notifications to the regulator; sign the 13F |
| Operations and data engineering | Own the golden sources; be told when a reference table or mapping breaks |
| Internal audit | Re-perform a reconciliation; trace any field to its source |

## 4. Goals and non-goals

**Goals**

- Every report derived from named golden sources, with the source record's id on the report.
- Completeness, accuracy and timeliness controls that run every working day, with the quarter replayable.
- Defects attributed to the control that found them first, with the date. "Did our controls work?" gets a factual
  answer.
- Back-reporting volumes and a draft errors and omissions notification for every defect found.
- The Form 13F built from the book of record, with its filing test, schema checks, reconciliation and a price check.

**Non-goals (this release)**

- Submitting to the regulator. The factory produces reports and evidence; submission stays with the current
  channel or approved reporting mechanism.
- Every field of every report. The first release covers the fields where errors have been found in practice
  (parties, instrument, quantity, price, venue, time, short-selling flag, decision maker, executor).
- EMIR, SFTR and fund reporting. They follow once the pattern is proven.

## 5. Requirements

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| F1 | Reports derived from golden sources, each carrying the source order id | P0 | Every field traceable to a source record | `transactions.expected` |
| F2 | LEIs validated with ISO 7064 check digits and against the registry status on the report date | P0 | A lapsed LEI is caught before submission | `identifiers.py` |
| F3 | Reportability from the regulator's instrument reference data on the trading date | P0 | Instruments out of scope are never reported | `InstrumentReference` |
| F4 | Pre-submission validation (format and single-report rules) | P0 | Same checks as today, plus agency capacity consistency | `transactions.validate` |
| F5 | Completeness reconciliation at T+2: one accepted report per reportable execution | P0 | Missing and duplicate reports listed by execution | `factory.detections` C3 |
| F6 | Accuracy reconciliation at T+2, field by field against golden sources | P0 | Every mismatching field named | C4 |
| F7 | Distribution monitors that need no golden source | P1 | Planted shifts in short-sale share, off-venue share, volumes and times flagged within a day | C5 |
| F8 | Timeliness against the UK working-day deadline | P0 | Late reports listed with the deadline missed | C6 |
| F9 | LEI renewal watch, 30 days ahead | P1 | Renewal raised before expiry | C7 |
| F10 | Attribution: which control found each defect first, and when | P0 | Credited only for findings the defect can cause | `factory.evaluate` |
| F11 | Remediation: cancellations and new reports per defect, plus a draft errors and omissions notification | P0 | Draft never sent; approval by a compliance officer | `factory.remediation`, `notification` |
| F12 | Form 13F: filing test, lines from the book, schema, reconciliation and price checks | P1 | Planted 13F defects each caught by at least one control | `thirteenf.py` |
| F13 | API with role-aware access | P1 | Front office cannot read reporting breaks | `/reporting/*`, `reporting.read` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Timeliness | Reconciliation results by 07:00 UK on T+2; monitors within an hour of each batch |
| Reproducibility | Any past day can be replayed from stored sources and gives the same result |
| Lineage | Every report and every finding names its source records |
| Retention | Reports, findings and remediation kept for the regulatory retention period |
| Segregation | Reporting analysts propose remediation; a compliance officer approves notifications |
| Calendars | Each deadline computed on the calendar its rule names, never the scheduler's default |

## 7. Success metrics

| Metric | Target |
| --- | --- |
| Planted and real defects found by T+2 reconciliation or earlier | 100% |
| Median days from a defect starting to its first detection | 2 working days or fewer |
| Reports never sent, found by the firm before the regulator | 100% |
| Late reports per quarter | 0 after the calendar fix |
| Errors and omissions notifications drafted within 5 working days of detection | 100% |
| Fields with documented lineage | 100% of reported fields |

## 8. Build or buy

Reporting engines and approved reporting mechanisms are a mature market, and the firm may already pay for one. They
check format; they cannot know what the firm should have reported. The differentiator is the reconciliation
against the firm's own golden sources and the attribution of each break. Recommendation: keep or buy the reporting
engine and the submission channel, and build the factory's controls, lineage and remediation in-house. Make
"returns accepted reports and rejections with our source ids" a requirement in any vendor evaluation.

## 9. Rollout

[launch-plan.md](launch-plan.md): reconcile last quarter in shadow first, so the team sees what the controls would
have found. Then switch the controls on one at a time and back-report what they find.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| Golden sources disagree with each other | Named owner per source; disagreements are findings, not overrides |
| Reconciliation floods the team on day one | Start with last quarter in shadow; group findings by root cause, not by report |
| Monitors raise false alarms in quiet markets | Thresholds per venue and per day of week; reviewed monthly |
| Back-reporting itself introduces errors | Cancellations and resubmissions go through the same validation and reconciliation |
| The regime changes (UK PS26/15 from 3 April 2028) | Field mapping and scope effective-dated; tracked by the change radar |

## 11. Open questions

1. Which golden source wins for the decision-maker field when the order system and the fund master disagree?
2. Should C3 and C4 run at T+1 evening as well as T+2 morning, so that more errors are fixed before the deadline?
3. Who owns the instrument scope table once the FCA's reference data becomes the golden source under PS26/15?
4. How far back must the current back-reporting go, given the new rules shorten the default period from five years to
   three?
