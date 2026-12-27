# Vendor evaluation playbook

How to put a shortlisted vendor through the same tests as the firm's own code before buying, so the build-or-buy
model scores the vendor on its own evidence instead of a stand-in.

## What the vendor runs, area by area

| Area | We provide (synthetic, nothing confidential) | The vendor returns | Standard |
| --- | --- | --- | --- |
| Pre-trade | Reference data, the restricted list over time, and the probe orders | A decision per probe, with the rule that fired | Every probe stopped |
| Disclosure data | The issuers and dates of the quarter's obligations | Shares outstanding per issuer and day, with effective dates | No missed or false obligation once our calendar is applied; errors reported without it |
| Surveillance | The intraday month: orders, executions, market data, broker statements | Alerts with the event ids behind each, at their defaults and at thresholds we set | Every clear planted case within 40 alerts a month; every outage noticed |
| Reporting | The quarter's executions and golden sources | The reports the engine would have sent, and its validation results | Our reconciliation finds no gap the engine introduced; field lineage per report |
| Regulatory content | The corpus's sources and dates | The items the feed delivered, with dates and links | Every item in the corpus delivered; dates as published |
| Personal trading | Employees, declared accounts, the month's requests and trades | Decisions per request; breaks per trade; attestation status | Planted breaches caught at their layer; no confidential reason shown to an employee |

The planted cases stay with the firm and are never shared. The vendor sees the inputs, not the answers.

## Clauses for the request for proposal and the contract

1. **Runs on our evidence.** The system can be run on the firm's synthetic data packs, and its outputs exported
   with the identifiers that link them to inputs (event ids, order ids, source records).
2. **Threshold and rule access.** The firm can set thresholds, rules and mappings itself, and see every change in an
   audit log.
3. **Rejections and validation results.** Every rejection, warning and validation result is available to the firm,
   with the source identifiers.
4. **Data handling.** Where firm data is shared, the contract says where it sits, who can see it and how it is
   deleted.
5. **Re-evaluation.** The firm may rerun the same tests each year and after each major release.
6. **Exit.** The firm's rules, thresholds, cases and history can be exported in documented formats.

A vendor that will not agree to clause 1 fails the control standard by default.

## Proof of concept, four to six weeks

| Week | What happens |
| --- | --- |
| 1 | Data packs delivered; the vendor loads them; we agree the output format |
| 2 to 3 | The vendor runs at its defaults, then at our thresholds; we score the output with the same code that scores our own products |
| 4 | Edge cases: outages, corporate actions, the replayed defects; the vendor explains each miss |
| 5 to 6 | The results go into the build-or-buy model as the vendor's own evidence, replacing the stand-in; decision record written |

## The decision record

One page per decision: the options, each one's evidence against the standard, the assumptions that changed since the
last run (with their source: quote, estimate, benchmark), the model's recommendation and robustness, and the
decision with its owner and date. It is kept with the strategy documents and reviewed a year later.

## Red flags

- Results only as screenshots or summaries, never as exportable alerts or decisions.
- Thresholds that only the vendor can change.
- "Our library covers that" without a run on our data.
- No way to tell which rule or scenario produced a given output.
