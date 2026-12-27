# PRD: Personal-trading pre-clearance

| | |
| --- | --- |
| Product | Pre-clearance of employees' personal trades, with post-trade review, attestation tracking and a probing monitor |
| Owner | Product manager, compliance technology |
| Stakeholders | Chief compliance officer; compliance analysts (code of ethics); surveillance; HR; every employee; internal audit |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

An instant, consistent answer to "may I make this trade?", for every employee. The decision uses everything the
firm knows: the restricted, grey and watch lists, the funds' staged, working and recent orders, the employee's desk,
the code of ethics and the holding period. It tells the employee no more than they need. After the trade, broker
feeds are matched to approvals. Quarterly transaction reports and annual holdings reports are tracked against their
deadlines. A monitor looks for employees using refusals to learn what the firm is doing.

## 2. Problem

1. **Requests go by e-mail.** A compliance analyst checks lists and the order system by hand. Answers take hours,
   vary between analysts, and leave no structured record.
2. **Front-running is found afterwards.** Surveillance (product 3) finds an employee who bought ahead of their desk's
   block order days later. Pre-clearance that could see the staged order would have refused the trade.
3. **A refusal can leak information.** "Denied: the firm is trading this name" tells the employee about the fund's
   order. "Denied: grey list" tells them about a confidential deal. Either can become the next insider-dealing case.
4. **Breaches are found by reconciliation, late.** Trades without approval, after a refusal, in a larger size or
   after the approval expired surface only when someone reconciles broker statements by hand.
5. **Attestations are chased by e-mail.** Late and missing quarterly reports and overdue holdings reports are tracked
   in a spreadsheet.

## 3. Users and jobs

| User | Job to be done |
| --- | --- |
| Employee | Know in seconds whether I may trade, and for how long the approval lasts |
| Compliance analyst | Decide the few requests that need judgement; see the real reasons for every refusal; work breaks |
| Chief compliance officer | Approve new issues and limited offerings; approve exceptions; set the policy |
| Surveillance | Receive look-forward cases (an employee trade followed by a fund trade in the issuer) and probing alerts |
| Internal audit | Evidence that every trade was pre-cleared or exempt, and every break was worked |

## 4. Goals and non-goals

**Goals**

- Decisions in seconds, the same way every time, for every employee and every instrument.
- Refusals for confidential reasons indistinguishable from each other, so they reveal nothing.
- The planted front-running and trading-ahead cases from product 3 refused before they happen.
- Every trade in the broker feeds matched to an approval or an exemption, within a day of the feed arriving.
- Quarterly reports and holdings reports tracked against their deadlines, with findings listed per employee.
- A policy chosen with evidence of what each option costs in approvals and what it prevents.

**Non-goals (this release)**

- Gifts, entertainment and outside business activities.
- Collecting broker feeds. The product consumes feeds from whichever aggregator the firm uses.
- Employees' family accounts beyond declared accounts. Each account must be declared to be checked.

## 5. Requirements

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| P1 | Checks in a fixed order: exempt, new issue, restricted, prohibited, short sale, grey, watch, firm activity, desk, holding period | P0 | Same request, same answer | `PreClearance.decide` |
| P2 | Restricted list applied through ADRs and options to the issuer | P0 | A call on a restricted issuer is refused | V6 caught |
| P3 | Firm activity: staged or working orders, and trades in the last N trading days | P0 | Planted same-day front-running refused | FR-1, FR-2 |
| P4 | Desk coverage for investment staff | P1 | Planted previous-day front-running refused | FR-3 |
| P5 | Generic message for confidential refusals; real reasons only to compliance | P0 | Employee view has no reasons; compliance view has them | `Decision.view`, `pa.review` |
| P6 | Approval valid until 23:59 for the quantity asked | P0 | Later or larger trades are breaks | V3, V4 |
| P7 | Holding period, effective-dated | P0 | 30 days, 60 from 15 January 2027 | `Policy.holding_period` |
| P8 | Post-trade review of broker feeds: no approval, undeclared account, after a refusal, outside the window, larger than approved, holding period | P0 | Every planted post-trade breach found; no breaks on clean trades | `replay` |
| P9 | Look-forward review: an employee trade followed by a fund trade in the issuer within seven days | P1 | Listed for compliance and surveillance | `replay` reviews |
| P10 | Attestation tracker: quarterly reports within 30 days of the quarter-end, trades in feeds missing from reports, holdings reports older than a year | P0 | Planted attestation breaches found | `replay` findings |
| P11 | Probing monitor: refusals for many different issuers in a few days | P1 | Planted probing found, no other employee flagged | P1 caught |
| P12 | Policy comparison on a replayed month | P1 | Approval rate and cases prevented per policy | `compare_policies` |
| P13 | API with identity checks | P0 | An employee may ask only for their own declared accounts and see only their own requests | `/pa/requests` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Latency | Decision in under two seconds, including the order-system lookup |
| Confidentiality | Grey list, watch list and fund orders never appear in anything an employee can see, including messages, error texts and timing |
| Privacy | Employees' holdings and trades visible to compliance and surveillance only |
| Audit | Every request, decision, review and exception in the audit log |
| Availability | If the service is down, the answer is "not approved"; trading waits |

## 7. Success metrics

| Metric | Target |
| --- | --- |
| Requests decided instantly (no manual review) | Above 95% |
| Planted front-running and trading-ahead cases prevented | 100% |
| Trades in broker feeds without pre-clearance or exemption | 0 unworked after one day |
| Breaks raised on trades without a breach | 0 |
| Quarterly reports filed on time | 100% |
| Distinct refusal messages that could reveal confidential information | 0 |
| Approval rate by desk | Reported each month; a sharp fall is a policy question |

## 8. Build or buy

Employee-compliance platforms exist and handle attestations, broker-feed collection and workflow well. The
differentiator is the decision itself: it must see the firm's staged and working orders and its grey and watch
lists, in real time, without leaking them. Recommendation: buy feed aggregation and attestation workflow if a
suitable platform is licensed. Build the pre-clearance decision service on the firm's own list and order data, and
integrate the two.

## 9. Rollout

[launch-plan.md](launch-plan.md): declared accounts and feeds first, then a month of shadow decisions, then
enforcement desk by desk, investment staff first.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| Staff find the policy too strict and stop trading, or trade without asking | Publish approval rates; explain the holding period and the generic message; post-trade review finds trades without approval |
| A message or an error leaks confidential information | One generic message for every confidential reason; tested; error texts reviewed |
| Broker feeds are incomplete | Declared-accounts register reconciled to feeds monthly; a missing feed is a finding |
| Probing alerts embarrass honest employees | The monitor raises a case for compliance, not an accusation; thresholds set high |
| The order system is slow or down | Fail closed: "not approved at this time" |

## 11. Open questions

1. Should desk coverage extend to research staff who cover an issuer but do not trade it?
2. How long should an approval last: the rest of the day, or a fixed number of hours?
3. Should the probing threshold differ for investment staff and others?
