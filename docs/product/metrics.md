# Metrics

Targets are product goals. Measured values on the synthetic firm are in the README, generated from `reports/`.

## North star

**Control effectiveness with evidence**: the share of the firm's compliance controls (pre-trade rules, disclosure
regimes, surveillance detectors, reports, personal-trading checks) that have current, automated evidence of working:
a control test, a shadow result, a harness run, a reconciliation or a passing requirement test from the last 30 days.

## Pre-trade compliance

| Metric | Definition | Target | Type |
| --- | --- | --- | --- |
| Restricted-list control gaps | Probe orders in restricted issuers not stopped by the restricted-list rule, per day | 0 | Effectiveness |
| Fills in restricted issuers | Detective control, per day | 0 | Effectiveness |
| Unexplained disagreements | Shadow disagreements no documented difference explains, per desk | 0 at cutover | Readiness |
| Desks enforcing | Desks in the enforcing stage | All, by end of rollout | Adoption |
| Override rate | Overrides ÷ blocks, per rule | Investigate above 5% | Rule quality |
| False-block escalations | Trader escalations upheld by compliance, per week | Falling | Experience |
| Rule change lead time | Request to effective, with backtest | Under 2 business days | Efficiency |
| p99 check latency | At the OMS boundary | Under 25 ms | Performance |
| Drafts approved unchanged | AI-drafted rules approved without edits | Tracked, not targeted | AI quality |

## Disclosure and position limits

| Metric | Definition | Target |
| --- | --- | --- |
| Late filings | Filings made after their deadline | 0 |
| Missed obligations | Found later by audit, vendor or regulator | 0 |
| False filings or disclosures | Filed because of a data error | 0 |
| Vendor disagreements resolved in time | Before the dependent filing deadline | 100% |
| Hard-limit breaches from orders the engine saw | India FPI limit, futures position limits | 0 |
| Draft-to-approval time | Analyst time per filing | Under 30 minutes |

## Surveillance

| Metric | Definition | Target |
| --- | --- | --- |
| Recall on planted cases | Per detector, clear cases | 100% |
| Alerts within capacity | Monthly alerts ≤ team capacity | Every month |
| Precision | True alerts ÷ alerts, per detector | Investigate below 10% |
| Outages detected | Injected outages flagged by the completeness check | 100% |
| Summary check pass rate | Summaries shown that passed all checks | 100% (failures fall back) |
| Median triage time | Alert open to closed or escalated | Down 30% with summaries |
| Closure quality | Supervisor-sampled closures with an adequate rationale | Above 95% |

## Regulatory reporting

| Metric | Definition | Target |
| --- | --- | --- |
| Defects found by T+2 | Share of defects (planted or real) first found by reconciliation or earlier | 100% |
| Days to first detection | Median, from the day a defect starts | 2 working days or fewer |
| Reports never sent, found by the firm | Before any regulator query | 100% |
| Late reports | Accepted after 23:59 on the next UK working day | 0 |
| Notifications drafted | Within 5 working days of detection | 100% |
| 13F reconciliation breaks at sign-off | K2 findings unexplained when the filing is signed | 0 |

## Regulatory change radar

| Metric | Definition | Target |
| --- | --- | --- |
| Applicable items found | Recall on the corpus and in audits | 100% |
| Owned and dated | Applicable items with an owner and a date within two working days | 100% |
| Open items past their date | Register rows open with a date already passed | 0 |
| Evidence behind "ready" | Ready items with all requirement tests passing | 100% |
| Duplicate rows | More than one row for the same change | 0 |
| Runway | Median days between triage and the date, for items that needed work | Rising |

## Personal trading

| Metric | Definition | Target |
| --- | --- | --- |
| Instant decisions | Requests decided without manual review | Above 95% |
| Planted cases prevented | Front-running and trading-ahead cases refused before the trade | 100% |
| Unworked breaks | Trades in feeds without approval or exemption, unworked after one day | 0 |
| False breaks | Breaks on trades with no breach | 0 |
| Attestations on time | Quarterly reports within 30 days of the quarter-end | 100% |
| Approval rate by desk | Approved ÷ requests, per desk, per month | Reported; a sharp fall is a policy question |

## How metrics are produced

Each product's metrics come from the same code paths as the evidence: `controls.py`, `shadow.py` and `rollout.py`
for pre-trade; `monitor.score` and `data_exceptions` for disclosure; `harness.py` and `summaries.evaluate` for
surveillance; `factory.evaluate` and `thirteenf.evaluate` for reporting; `triage.evaluate` and `register` for the
radar; `replay.evaluate` and `compare_policies` for personal trading. In production they would be emitted daily to the metrics store and reviewed weekly with compliance
leadership.
