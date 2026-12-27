# Launch plan: disclosure and position-limit monitor

The monitor replaces a manual process that works most of the time, so the launch proves it agrees with that
process, explains every difference, and is never the reason a deadline is missed.

## Stages

| Stage | What happens | Exit gate |
| --- | --- | --- |
| 1. Calibration | Regimes reviewed by legal; calendars checked against official holiday lists; vendor feeds connected | Legal sign-off per regime; calendar tests pass |
| 2. Parallel run (one quarter-end) | Monitor and spreadsheets both run; analysts reconcile daily | Every difference explained; none caused by the monitor being wrong |
| 3. Primary with checks | Monitor is primary; spreadsheets kept for the next quarter-end as a check | Second quarter-end without an unexplained difference |
| 4. Headroom in pre-trade | Warnings in advisory mode for desks in product 1's advisory stage; then blocks for legal limits | Desk heads agree warnings are useful; blocks tested in shadow |
| 5. Decommission spreadsheets | Spreadsheets archived | Compliance officer sign-off |

Cutover order by regime: **futures position limits and India's foreign-investor limit first** (hard limits, simple
counts, highest consequence), then **short selling** (daily, mechanical), then **13D/13G** (judgement-heavy, legal
review of edge cases), then **India takeover code**.

## The quarter-end rehearsal

Quarter-ends drive 13G initial filings and amendments. Before the first live quarter-end, rehearse with the
synthetic storylines in this repository:

- a holding above 5% only inside the quarter (no filing);
- a crossing at the quarter-end with a deadline that falls on a weekend;
- a passive crossing caused by a buyback;
- a vendor units error during the quarter-end week;
- an amendment due across a public holiday.

The expected results are in the README; the rehearsal passes when the monitor, the analysts and (if bought) the
vendor tool all agree.

## Roles

| Role | Responsibility |
| --- | --- |
| Regulatory reporting lead | Owns the parallel run and the daily reconciliation |
| Legal | Regime interpretation sign-off; edge cases |
| Reference data operations | Vendor disagreements and the corporate-actions calendar |
| Compliance officer | Filing approvals; hard-limit breach escalation |
| Product manager | Gates, metrics, issue triage, communications |

## Communications

- Weekly status to compliance leadership: obligations found, differences with the manual process and their causes,
  vendor exceptions.
- Desk heads: one-page note on what a headroom warning means, before warnings are switched on.
- Operations: the data exceptions queue and its daily deadline.

## Rollback

During stages 2 and 3 the spreadsheets remain available. Headroom warnings and blocks have per-desk flags in the
pre-trade engine.
