# PRD: Ownership, short-position and position-limit monitor

| | |
| --- | --- |
| Product | Disclosure and position-limit monitor, draft filings, pre-trade headroom |
| Owner | Product manager, compliance technology |
| Stakeholders | Regulatory reporting team; compliance officers; legal; operations (corporate actions, reference data); trading desks; product 1 team |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

One monitor that aggregates the firm's holdings the way each regime counts them, determines every disclosure filing
and holding-limit breach with its deadline on the correct calendar, explains why it arose, drafts the filing for
approval, and tells the pre-trade engine before an order would cross a threshold.

## 2. Problem

Today ownership and short-position monitoring is a set of spreadsheets fed by an end-of-day position file and a
single shares-outstanding feed:

1. **Deadlines are computed by hand.** Each regime has its own calendar and cut-off: SEC business days skip federal
   holidays on which the exchanges are open; EU and UK short-selling notifications are due the next trading day; the
   UK regime changed on 13 July 2026; India counts working days. Errors are silent until a filing is late.
2. **A single vendor is a single point of failure.** A wrong or stale shares-outstanding figure produces a missed
   filing or a false one, including a false public disclosure of a short position.
3. **Passive crossings surprise people.** A buyback can take a holding over a threshold with no trade at all; nobody
   is watching the denominator.
4. **Hard limits are found after the trade.** India's limit for a foreign portfolio investor group and futures
   position limits are breaches, not filings, yet nothing stops the order that causes them.
5. **No audit trail of how a number was reached.** Analysts rebuild the holding behind each filing by hand.

## 3. Users and jobs

| User | Job to be done |
| --- | --- |
| Regulatory reporting analyst | See every obligation due, with the holding behind it, and prepare filings on time |
| Compliance officer | Approve filings; know about hard-limit breaches immediately; evidence for regulators |
| Trader / portfolio manager | Be warned before an order creates a filing, and stopped before it breaks a legal limit |
| Reference data operations | Know when vendors disagree, and which corporate actions are pending |
| Legal | Regime interpretations encoded once, reviewed, and cited |

## 4. Goals and non-goals

**Goals**

- Every obligation in scope found, with the right deadline, cause and holding breakdown.
- No missed or false obligation from vendor data errors without a person having seen the disagreement.
- Headroom for pre-trade: warn before thresholds, block before legal limits.
- Draft filings with maker-checker approval; submission stays manual.

**Non-goals (this release)**

- Submitting filings to regulators automatically.
- Group formation, voting-power analysis and cash-settled derivatives treatment for 13D/13G beyond the share
  equivalents modelled here (legal input required).
- Takeover-panel dealing disclosures, Form SHO (compliance date now 2 January 2028), Form 13F.

## 5. Requirements

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| D1 | Aggregate holdings per regime: firm-wide long, firm-wide net short, investor group | P0 | Drill-down shows every position and its conversion to shares | `monitor.aggregate`, `breakdown` |
| D2 | US 13G for qualified institutional investors: quarter-end, month-end above 10%, ±5% and material-change amendments | P0 | Deadlines on SEC business days, 10 p.m. ET cut-off; storyline dates correct | `Schedule13G` |
| D3 | US 13D: 5 business days; amendments in 2 business days at a 1% change | P0 | Columbus Day skipped | `Schedule13D` |
| D4 | EU short selling: 0.1% steps, public from 0.5%, 15:30 next trading day | P0 | Up and down crossings notified | `eu_short_selling` |
| D5 | UK short selling with the 13 July 2026 regime change | P0 | Old regime public at 0.5%, 15:30; new regime 23:59 T+1, no individual publication | `uk_short_selling` |
| D6 | India takeover code Reg 29 and the foreign-investor 10% limit | P0 | Breach deadline from settlement; resolution recorded | `IndiaSast`, `IndiaFpiLimit` |
| D7 | Futures position limits with aggregation and the independent account controller exemption outside the spot month | P0 | Spot month from the day before first notice | `PositionLimits` |
| D8 | Cause of each crossing: trade, corporate action, or both | P0 | Buyback crossing labelled "corporate action" | `cause_of` |
| D9 | Two vendors, a corporate-actions calendar, and disagreements routed to a person | P0 | Scored against the truth; no confirmed false obligation from a single-vendor error | `run_dual`, `calendar_adjusted` |
| D10 | Pre-trade headroom: warn on thresholds, block on legal limits | P0 | FPI and futures limits block in shadow | `headroom.py` |
| D11 | Draft filings with the holding breakdown, approved by a compliance officer other than the preparer | P1 | Maker cannot approve | `filings.py` |
| D12 | Data exceptions queue for vendor disagreements | P1 | Each issuer-day disagreement above tolerance listed | `data_exceptions` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Correctness | Integer and fraction arithmetic; "more than 5%" and "5% or more" encoded as written |
| Timeliness | Obligations computed by 07:00 local for each region on the next business day; intraday for headroom |
| Explainability | Every obligation links to its rule, its holding breakdown and the data source used |
| Calendars | Holiday calendars maintained per regime, reviewed annually, tested |
| Auditability | Filing drafts, approvals and data overrides recorded in the audit chain |

## 7. Success metrics

| Metric | Target |
| --- | --- |
| Late filings | 0 |
| Missed obligations found later (by audit, regulator or vendor) | 0 |
| False filings or public disclosures caused by data | 0 |
| Vendor disagreements resolved before the filing deadline | 100% |
| Hard-limit breaches caused by an order the engine saw | 0 |
| Analyst time to prepare a filing | Under 30 minutes, from draft to approval request |

## 8. Build or buy

Several vendors sell shareholding-disclosure monitoring with regime content maintained by their legal teams; that
content is the expensive part to build. The recommendation is to **buy regime content where it covers the firm's
regimes and keep the firm-side pieces**: aggregation across the firm's entities and instruments, the two-vendor
reconciliation with the corporate-actions calendar, the headroom interface to pre-trade, and the evidence. This
repository is the reference for evaluating a vendor: run the same storylines through the vendor and compare
obligations and deadlines.

## 9. Rollout

[launch-plan.md](launch-plan.md): a parallel run against the current spreadsheets for one quarter-end, then cutover
regime by regime.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| Regime interpretation wrong | Legal review of each regime; citations in code; tests on worked examples |
| Both vendors wrong in the same way (e.g. both stale on an effective date) | Corporate-actions calendar; issuer filings as a third source for exceptions |
| Calendar errors | Calendars tested against published holiday lists; annual review |
| Over-warning traders | Warn only on crossings caused by the order; tune with desk heads in advisory |
| Hard-limit block on stale data | Freshness checks; data exceptions escalate to compliance immediately |

## 11. Open questions

1. Which entities and accounts aggregate for each regime under the firm's legal structure (legal to confirm)?
2. Should 13G material-change amendments use 1% as the firm's policy threshold for "material"?
3. Should the UK aggregated publication be monitored for the firm's own contribution?
4. Who signs off a reclassification to foreign direct investment instead of divesting?
