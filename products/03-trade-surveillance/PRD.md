# PRD: Trade surveillance with a model-testing harness

| | |
| --- | --- |
| Product | Market abuse surveillance: detectors, alert workflow, calibration harness, checked alert summaries |
| Owner | Product manager, compliance technology |
| Stakeholders | Head of surveillance; surveillance analysts and supervisors; compliance officers; model risk; data engineering; internal audit |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

Surveillance that can show it works. Six detectors cover the abuse patterns most relevant to an investment manager;
every detector comes with a harness that measures recall on planted cases, shows what each threshold costs in alerts,
samples below the line, tunes within the team's capacity, and proves that data outages are noticed. Alert summaries
help analysts triage, and are checked so they never state a number that is not in the evidence or reach a
conclusion.

## 2. Problem

1. **Nobody can say whether an alert would fire.** Regulators have repeatedly found surveillance that silently
   failed: alert logic that could never trigger, feeds that were incomplete, thresholds nobody had tested (FCA
   Market Watch 79, May 2024; Market Watch 86, October 2026). The current system has no tests of its own detectors.
2. **Thresholds are set once and defended forever.** Calibration is reviewed annually against volumes, not against
   whether the alerts catch anything.
3. **Too many alerts of one kind.** Spoofing alerts from a systematic fund's normal quoting bury the rest; the team
   closes them in bulk, which is a finding waiting to happen.
4. **Data gaps go unnoticed.** A lost cancel feed or a market data outage at the close makes a detector blind with no
   error.
5. **Triage is slow.** Analysts rebuild the story of each alert from raw events.

## 3. Users and jobs

| User | Job to be done |
| --- | --- |
| Surveillance analyst | Triage alerts quickly and consistently; record why an alert was closed |
| Surveillance supervisor | Quality-check closures; own escalated cases; four eyes |
| Model owner (surveillance) | Show each detector works; set thresholds with evidence; approve changes |
| Compliance officer | Decide on suspicious transaction and order reports; evidence for regulators |
| Data engineering | Know when a feed is incomplete, before surveillance relies on it |
| Model risk / internal audit | Independent review of calibration and testing |

## 4. Goals and non-goals

**Goals**

- Coverage of spoofing/layering, wash trades, marking the close, front-running by employees, trading ahead of
  watch-list events, and unfair internal crosses.
- For every detector: measured recall on planted cases, alert volume and precision, threshold sweeps, below-the-line
  review, and a calibration tuned within capacity and inside policy limits.
- Completeness checks on every feed, against the control totals each source sends.
- Alert summaries that pass three checks before an analyst sees them.
- A case workflow with rationale, four eyes on escalated cases, and an audit trail.

**Non-goals (this release)**

- Communications surveillance (e-mail, chat, voice).
- Cross-venue order book reconstruction; detectors use the firm's own orders plus minute bars.
- Automated filing of suspicious transaction and order reports.

## 5. Requirements

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| S1 | Six detectors producing candidates with features and event ids | P0 | Every clear planted case is caught at the default calibration | `detectors.py` |
| S2 | Calibration separate from detection; changes approved by a supervisor or compliance officer | P0 | Analyst cannot approve own proposal | `CalibrationChanges` |
| S3 | Scorecard: alerts, true alerts, recall, precision per detector | P0 | Generated from planted ground truth | `harness.scorecard` |
| S4 | Threshold sweeps for each detector's main threshold | P0 | Monotonic alert volume | `harness.sweep` |
| S5 | Below-the-line sampling within a band of each threshold | P0 | Planted near-misses listed | `harness.below_the_line` |
| S6 | Tuning within alert capacity and inside policy limits | P1 | Never chooses outside limits; reports what it gives up | `harness.tune` |
| S7 | Completeness: received vs control totals per feed and day; market data gaps per instrument | P0 | Each outage experiment flagged | `harness.completeness` |
| S8 | Outage experiments: remove part of a feed and measure what the detectors miss | P1 | Cases lost listed per outage | `harness.outage_experiments` |
| S9 | Alert workflow: close with rationale, escalate to a case, supervisor closes, four eyes | P0 | Opener cannot close own case; rationale of at least 20 characters | `cases.py` |
| S10 | Alert summaries checked for unsupported numbers, missing key facts and conclusions | P1 | Faulty writers fail; template passes | `summaries.py` |
| S11 | Model-backed summary writer behind the same checks, optional | P2 | Runs only when an endpoint is configured | `LLMWriter` |
| S12 | Personal-account trades from broker feeds linked to employees and desks | P0 | Front-running detector uses desk access | `simulate.py`, `front_running` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Timeliness | T+1 alerts by 09:00 local; intraday for spoofing on high-risk desks in a later phase |
| Explainability | Every alert lists its events, features and the threshold it crossed |
| Reproducibility | A calibration run on the same data gives the same alerts; harness results stored with each calibration change |
| Data | Every feed has a control total and a completeness check; gaps are exceptions, not silence |
| Privacy | Personal-account data visible to surveillance and compliance only |
| Model governance | Detectors and the summary writer listed in the model inventory, with owners and annual review |

## 7. Success metrics

| Metric | Target |
| --- | --- |
| Recall on planted cases per detector (clear cases) | 100% |
| Recall on planted cases overall | Reported; rising with each calibration |
| Alerts within team capacity | Yes, every month |
| Precision per detector | Reported; investigate a detector below 10% |
| Feed gaps detected by the completeness check | 100% of injected outages |
| Alert summaries passing all checks | 100% shown to analysts; failures fall back to the template |
| Median time to triage an alert | Down 30% after summaries are switched on |

## 8. Build or buy

Surveillance vendors provide detectors and case management; the differentiator is evidence. Whatever runs the
detectors, the harness should be the firm's own: planted cases, sweeps, below-the-line samples, completeness checks
and outage experiments run against any detector that emits alerts with event ids. Recommendation: buy the detection
platform if one is already licensed, build the harness and the summary checks, and make "runs on our harness" a
requirement in the vendor evaluation.

## 9. Rollout

[launch-plan.md](launch-plan.md): parallel run against the current system for a month, calibration sign-off per
detector, then cutover by detector.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| Tuning overfits the planted cases | Policy limits on thresholds; planted cases written by someone other than the model owner; new cases each review |
| Planted cases do not resemble real abuse | Build cases from enforcement actions and internal case history; review with surveillance analysts |
| Summaries bias analysts | Summaries state facts only; no conclusions allowed; evidence always shown next to the summary |
| Analysts close noisy alerts in bulk | Bulk closure not offered; supervisor sampling of closures |
| Feed changes silently break a detector | Completeness checks; harness re-run on every change to a feed or detector |

## 11. Open questions

1. Which accounts behind information barriers should be excluded from trading-ahead alerts, and who certifies them?
2. What alert capacity should calibration plan for: current headcount, or headcount after summaries reduce triage time?
3. Should front-running look back to the previous trading day by default, given the miss shown by the harness?
4. Who independently writes planted cases each year: second line, internal audit, or an external party?
