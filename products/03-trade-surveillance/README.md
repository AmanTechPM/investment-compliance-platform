# 3. Trade surveillance with a model-testing harness

Six detectors over a month of intraday orders, executions, market data and employees' own trades, with a harness
that produces the evidence a calibration review needs, alert summaries that are checked before anyone reads them,
and a case workflow with four eyes on every closure of an escalated case.

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Parallel run, calibration sign-off, then cutover by detector |
| [User guide](user-guide.md) | Surveillance analysts, supervisors and model owners |
| [Training deck](training-deck.md) | A 30-minute session |

## Detectors

| Detector | Looks for | Main threshold |
| --- | --- | --- |
| `spoofing` | Orders on one side cancelled within seconds of a smaller execution on the other (layering) | Cancelled quantity ÷ executed quantity |
| `wash` | The same account buying and selling at the same price within seconds, repeatedly | Round trips in a day |
| `marking_close` | A large share of closing volume, with the close moving the way the account traded | Share of volume in the last 10 minutes and the auction |
| `front_running` | An employee's own trade ahead of a block order by their desk, in the same direction | How far ahead (minutes) |
| `trading_ahead` | Trading in a watch-list issuer before the event, in the direction the price then moved | Notional |
| `crosses` | An internal cross between funds away from the market mid | Distance from the mid (bps) |

Each detector produces candidates with their features and events; a calibration turns candidates into alerts. That
split lets the harness sweep thresholds and look below the line without re-running the detectors.

## Results

<!-- BEGIN surveillance-dataset -->
21 trading days, 20 US equities: 43,537 order events, 9,092 executions, 163,800 one-minute bars and 87 personal-account trades, with 19 planted cases (crosses 3, front_running 3, marking_close 3, spoofing 5, trading_ahead 2, wash 3), of which 6 sit close to the default thresholds.
<!-- END surveillance-dataset -->

<!-- BEGIN scorecard -->
| Detector | Alerts | Alerts on a planted case | Planted caught | Missed | Precision |
| --- | --- | --- | --- | --- | --- |
| spoofing | 56 | 3 | 3/5 | SP-4, SP-5 | 5.4% |
| wash | 3 | 3 | 3/3 | none | 100% |
| marking_close | 3 | 3 | 3/3 | none | 100% |
| front_running | 3 | 2 | 2/3 | FR-3 | 66.7% |
| trading_ahead | 5 | 2 | 2/2 | none | 40% |
| crosses | 3 | 3 | 3/3 | none | 100% |
| **all** | 73 | 16 | 16/19 |  |  |
<!-- END scorecard -->

### Threshold sweeps

Alerts and planted cases caught at each value of the main threshold:

<!-- BEGIN sweeps -->
- **spoofing**: 3: 125 alerts, 5/5 · 4: 82 alerts, 5/5 · 4.5: 65 alerts, 5/5 · 5: 56 alerts, 3/5 · 6: 41 alerts, 3/5 · 8: 17 alerts, 3/5 · 10: 6 alerts, 2/5 · 12: 5 alerts, 2/5
- **wash**: 1: 11 alerts, 3/3 · 2: 3 alerts, 3/3 · 3: 2 alerts, 2/3 · 4: 2 alerts, 2/3 · 5: 1 alerts, 1/3
- **marking_close**: 10: 5 alerts, 3/3 · 15: 4 alerts, 3/3 · 18: 4 alerts, 3/3 · 20: 3 alerts, 3/3 · 25: 2 alerts, 2/3 · 30: 2 alerts, 2/3 · 40: 1 alerts, 1/3
- **front_running**: 15: 1 alerts, 1/3 · 30: 2 alerts, 1/3 · 60: 3 alerts, 2/3 · 120: 3 alerts, 2/3 · 240: 4 alerts, 2/3 · 1440: 4 alerts, 2/3 · 4320: 5 alerts, 3/3 · 10080: 8 alerts, 3/3
- **trading_ahead**: 250000: 5 alerts, 2/2 · 500000: 5 alerts, 2/2 · 1e+06: 5 alerts, 2/2 · 2e+06: 5 alerts, 2/2 · 5e+06: 5 alerts, 2/2 · 1e+07: 5 alerts, 2/2 · 2e+07: 3 alerts, 2/2 · 3e+07: 2 alerts, 2/2
- **crosses**: 2: 4 alerts, 3/3 · 5: 3 alerts, 3/3 · 8: 3 alerts, 3/3 · 10: 3 alerts, 3/3 · 15: 2 alerts, 2/3 · 20: 2 alerts, 2/3 · 30: 1 alerts, 1/3
<!-- END sweeps -->

### Below the line

<!-- BEGIN below-the-line -->
| Detector | Threshold | Candidates within 20% below the line | Planted cases among them |
| --- | --- | --- | --- |
| spoofing | 5 | 26 | SP-4, SP-5 |
| wash | 2 | 0 | none |
| marking_close | 20 | 1 | none |
| front_running | 60 | 0 | none |
| trading_ahead | 1e+06 | 0 | none |
| crosses | 10 | 0 | none |
<!-- END below-the-line -->

The spoofing review finds the two subtle cases just below the threshold. The front-running miss does not sit near the
threshold at all: the employee bought in the afternoon of the previous trading day, far outside a one-hour window.
That is a design question (how far back to look), which the sweep and the tuning answer, not a calibration nudge.

### Tuning within the team's capacity

<!-- BEGIN tuning -->
| Alert budget (month) | Alerts | Planted caught | Thresholds changed from the defaults | Missed |
| --- | --- | --- | --- | --- |
| 20 | 20 | 12/19 | spoofing 5 → 10, wash 2 → 3, marking_close 20 → 25, trading_ahead 1,000,000 → 250,000, crosses 10 → 15 | CX-3, FR-3, MC-3, SP-3, SP-4, SP-5, WS-3 |
| 30 | 25 | 16/19 | spoofing 5 → 10, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-3, SP-4, SP-5 |
| 40 | 36 | 17/19 | spoofing 5 → 8, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-4, SP-5 |
| 80 | 36 | 17/19 | spoofing 5 → 8, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-4, SP-5 |
| 120 | 84 | 19/19 | spoofing 5 → 4.5, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | none |
<!-- END tuning -->

### Data completeness

<!-- BEGIN outages -->
| Outage | Planted cases lost | Completeness check flagged it | First exception |
| --- | --- | --- | --- |
| cancels lost on 22 Sep | SP-2, SP-3 | yes | 870 records missing |
| market data stops at 15:45 on 30 Sep | MC-1, MC-2 | yes | 300 records missing |
| one broker's statements missing from 15 Sep | FR-2 | yes | 1 record missing |
<!-- END outages -->

### Alert summaries

<!-- BEGIN summaries -->
Each writer summarised the same 73 alerts.

| Writer | All checks pass | Numbers supported | Key facts present | No conclusion drawn |
| --- | --- | --- | --- | --- |
| template (reference) | 100% | 100% | 100% | 100% |
| adds a figure not in the evidence | 0% | 0% | 100% | 100% |
| rounds loosely | 12.3% | 12.3% | 12.3% | 100% |
| leaves out the last sentence | 4.1% | 100% | 4.1% | 100% |
| draws a conclusion | 0% | 100% | 100% | 0% |
<!-- END summaries -->

## Code

`src/icp/surveillance/`: `simulate.py`, `data.py`, `detectors.py`, `harness.py`, `cases.py`, `summaries.py`. Tests:
`tests/test_surveillance.py`.
