# 2. Ownership, short-position and position-limit monitor

Aggregates the firm's holdings the way each regime counts them, works out every filing and limit obligation with
its deadline on the right calendar, says why each one arose, drafts the filing for approval, and gives the pre-trade
engine the headroom to warn before a threshold or block before a legal limit.

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Parallel run against the current process, then cutover by regime |
| [User guide](user-guide.md) | Disclosure analysts and compliance officers |
| [Training deck](training-deck.md) | A 30-minute session |

## Regimes

| Regime | Counts | Threshold | Deadline | Implemented in |
| --- | --- | --- | --- | --- |
| US Schedule 13G (qualified institutional investor) | Firm-wide long, incl. rights to acquire within 60 days | Above 5% at a quarter-end; above 10% at a month-end; ±5% after that | 45 days after the quarter-end; 5 business days after the month-end; 10 p.m. ET filing cut-off | `regimes.Schedule13G` |
| US Schedule 13D | Same | Above 5%; changes of 1% or more | 5 business days; amendments in 2 | `regimes.Schedule13D` |
| EU short selling | Firm-wide net short, delta-adjusted | 0.1% and each 0.1%; public from 0.5% | 15:30 next trading day | `regimes.eu_short_selling` |
| UK short selling | Same | 0.2% and each 0.1% | Before 13 July 2026: 15:30 next trading day, public from 0.5%; from 13 July 2026: 23:59 T+1, aggregated publication only | `regimes.uk_short_selling` |
| India takeover code, Reg 29 | Investor group, long | 5%, then changes of more than 2% | 2 working days | `regimes.IndiaSast` |
| India foreign portfolio investor limit | Investor group, long | Must stay below 10% | Divest or reclassify within 5 trading days of settlement | `regimes.IndiaFpiLimit` |
| Futures position limits | Accounts the firm controls; independent controllers only in the spot month | Spot month, single month, all months | Immediate | `limits.PositionLimits` |

Sources and simplifications: [docs/regulatory-sources.md](../../docs/regulatory-sources.md).

## Results

<!-- BEGIN obligations-full -->
33 obligations (UK SSR 4, EU SSR 17, India SAST 2, India FPI limit 2, US 13G 4, Position limits 2, US 13D 2).

| Date | Regime | Obligation | Issuer | Holding | Deadline | Cause |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07-06 | UK SSR | notification | UK02 | 0.21% | 2026-07-07 15:30 BST | trade |
| 2026-07-13 | EU SSR | notification | EU03 | 0.10% | 2026-07-14 15:30 CEST | trade |
| 2026-07-13 | UK SSR | notification | UK02 | 0.37% | 2026-07-14 23:59 BST | trade |
| 2026-07-15 | India SAST | Reg 29(1) disclosure | IN04 | 5.00% | 2026-07-17 23:59 IST | trade |
| 2026-07-15 | UK SSR | notification | UK02 | 0.42% | 2026-07-16 23:59 BST | trade |
| 2026-07-20 | UK SSR | notification | UK02 | 0.55% | 2026-07-21 23:59 BST | trade |
| 2026-07-24 | EU SSR | notification | EU09 | 0.16% | 2026-07-27 15:30 CEST | trade |
| 2026-07-28 | EU SSR | notification | EU09 | 0.21% | 2026-07-29 15:30 CEST | trade |
| 2026-07-29 | EU SSR | notification | EU09 | 0.16% | 2026-07-30 15:30 CEST | trade |
| 2026-07-31 | EU SSR | notification | EU03 | 0.20% | 2026-08-03 15:30 CEST | trade |
| 2026-08-05 | EU SSR | notification | EU09 | 0.00% | 2026-08-06 15:30 CEST | trade |
| 2026-08-10 | India FPI limit | limit breach: divest or reclassify | IN07 | 10.06% | 2026-08-18 23:59 IST | trade |
| 2026-08-13 | EU SSR | notification | EU03 | 0.30% | 2026-08-14 15:30 CEST | trade |
| 2026-08-17 | India FPI limit | breach resolved | IN07 | 9.80% |  | trade |
| 2026-08-20 | India SAST | Reg 29(2) disclosure | IN04 | 7.02% | 2026-08-24 23:59 IST | trade |
| 2026-08-25 | EU SSR | notification | EU03 | 0.41% | 2026-08-26 15:30 CEST | trade |
| 2026-08-31 | EU SSR | notification | EU09 | 0.14% | 2026-09-01 15:30 CEST | trade |
| 2026-08-31 | US 13G | amendment | US17 | 10.30% | 2026-09-08 22:00 EDT | trade |
| 2026-09-01 | EU SSR | notification | EU09 | 0.29% | 2026-09-02 15:30 CEST | trade |
| 2026-09-02 | EU SSR | notification | EU09 | 0.16% | 2026-09-03 15:30 CEST | trade |
| 2026-09-04 | EU SSR | notification | EU09 | 0.21% | 2026-09-07 15:30 CEST | trade |
| 2026-09-08 | EU SSR | notification | EU09 | 0.19% | 2026-09-09 15:30 CEST | trade |
| 2026-09-08 | Position limits | spot month SWH-U26 limit breach | SWH | 626 contracts | 2026-09-08 23:59 EDT | trade |
| 2026-09-10 | Position limits | breach resolved | SWH | 321 contracts |  | trade |
| 2026-09-17 | EU SSR | notification | EU09 | 0.24% | 2026-09-18 15:30 CEST | trade |
| 2026-09-21 | EU SSR | notification | EU09 | 0.11% | 2026-09-22 15:30 CEST | trade |
| 2026-09-22 | EU SSR | notification | EU09 | 0.03% | 2026-09-23 15:30 CEST | trade |
| 2026-09-30 | US 13G | initial filing | US05 | 5.40% | 2026-11-16 22:00 EST | trade |
| 2026-09-30 | US 13G | initial filing | US29 | 5.16% | 2026-11-16 22:00 EST | corporate action |
| 2026-09-30 | US 13G | initial filing | US33 | 5.20% | 2026-11-16 22:00 EST | trade |
| 2026-10-05 | US 13D | initial filing | US23 | 5.30% | 2026-10-13 22:00 EDT | trade |
| 2026-10-22 | EU SSR | notification | EU08 | 0.20% | 2026-10-23 15:30 CEST | trade |
| 2026-10-26 | US 13D | amendment | US23 | 6.39% | 2026-10-28 22:00 EDT | trade |
<!-- END obligations-full -->

### Two vendors, a corporate-actions calendar, and the truth

Vendor A is a day late with corporate actions and has a units error (×10) for one issuer for a week; vendor B is ten
business days late and overstates one issuer's share count by 3%. Corrections from an announced corporate-actions
calendar are applied until a vendor catches up. "Both, disagreements to a person" confirms an obligation only when
both sources agree and sends the rest to an analyst.

<!-- BEGIN vendors -->
| Shares outstanding from | Corporate-actions calendar | Missed obligations | False obligations | Sent for review |
| --- | --- | --- | --- | --- |
| Vendor A only | no | 2 | 1 | 0 |
| Vendor B only | no | 1 | 5 | 0 |
| Lower of the two | no | 1 | 5 | 0 |
| Both, disagreements to a person | no | 1 | 1 | 5 |
| Vendor A only | yes | 1 | 0 | 0 |
| Vendor B only | yes | 0 | 0 | 0 |
| Lower of the two | yes | 0 | 0 | 0 |
| Both, disagreements to a person | yes | 0 | 0 | 1 |
<!-- END vendors -->

The headroom check is what the pre-trade engine calls before every order; its warnings and blocks appear in the
product 1 shadow results under "disclosure headroom" and "position limits".

## Code

`src/icp/disclosure/`: `regimes.py`, `monitor.py`, `limits.py`, `headroom.py`, `filings.py`. Tests:
`tests/test_disclosure.py`.
