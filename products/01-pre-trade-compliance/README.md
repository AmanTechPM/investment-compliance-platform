# 1. Pre-trade compliance and restricted lists

Every order is checked before it reaches the market against the rules in force for its fund on that day: restricted
and grey lists, concentration and ownership limits, prohibited instruments, locates for short sales, order size,
disclosure thresholds and futures position limits (the last two from [product 2](../02-disclosure-monitor/)).

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Shadow, advisory and enforcing stages, gates, rollback |
| [User guide](user-guide.md) | Traders, compliance analysts and officers |
| [Training deck](training-deck.md) | A 30-minute session per audience |

## What is different from a typical pre-trade engine

- **Look-through by default.** A restricted issuer is restricted in every instrument: ADRs, options, convertibles and
  CDS map to their issuer, and concentration and ownership limits count them in share or exposure equivalents.
- **Rules are data, with citations.** `src/icp/data/rulebook.toml` holds every rule with its source, effective dates
  and version. A typo fails validation instead of silently passing orders.
- **Positions plus open orders.** Limits apply to yesterday's positions, plus today's working orders, plus the order.
- **Exact arithmetic.** Limits compare exact fractions; nothing is rounded before the comparison.
- **Role-aware explanations.** A trader learns that an order is blocked or held and what to do next; compliance sees
  the rule, the source and the numbers. The grey list is never named to the front office.
- **Maker-checker everywhere.** List changes, rule changes and overrides are requests someone else approves; lifting
  a restriction needs two approvals. Every step lands in a hash-chained audit log.
- **Evidence before cutover.** Shadow mode, desk rollout gates, rule backtests and daily control tests are part of
  the product, not a project afterwards.

## Results

<!-- BEGIN shadow-summary -->
The legacy engine's 9,935 recorded decisions were replayed with 0 mismatches, and the new engine disagreed on 53 orders: 20 orders that traded would have been stopped, 3 that were stopped would have passed, and 30 would have carried a new warning.

| Disagreement | Orders | What it means |
| --- | --- | --- |
| new control | 36 | A check the legacy engine did not have stopped or flagged the order |
| intended change | 3 | Counting today's open orders, as designed |
| data difference | 1 | The reconciled shares-outstanding figure instead of one vendor's |
| legacy defect | 1 | The legacy engine got it wrong (rounding) |
| combination | 9 | Two documented differences together |
| unexplained | 3 | No documented difference explains it: investigate before cutover |
<!-- END shadow-summary -->

<!-- BEGIN planted-orders -->
| Planted order | Date | Fund | Legacy | New | Explained as |
| --- | --- | --- | --- | --- | --- |
| P1 restricted issuer via ADR | 2026-08-10 | GEF | pass | block | new control (look-through) |
| P1 restricted issuer via option | 2026-08-12 | QNT | pass | block | new control (look-through) |
| P1 restricted issuer via CDS | 2026-08-13 | CRD | pass | block | new control (look-through) |
| P1 restricted issuer via convertible | 2026-08-14 | CRD | pass | block | new control (look-through) |
| P5 rule effective date | 2026-08-18 | CRD | block | pass | unexplained |
| P6 grey list | 2026-08-19 | GEF | pass | review | new control (grey list) |
| P5 rule effective date | 2026-08-20 | CRD | block | pass | unexplained |
| P5 rule effective date | 2026-08-25 | CRD | block | pass | unexplained |
| P6 grey list | 2026-08-26 | EOF | pass | review | new control (grey list) |
| P6 grey list | 2026-09-01 | GEF | pass | review | new control (grey list) |
| P2 open orders | 2026-09-22 | GEF | pass | block | intended change (open orders) |
| P4 rounding | 2026-09-24 | EOF | pass | block | legacy defect (exact arithmetic) |
| P3 shares-outstanding source | 2026-10-07 | GEF | pass | block | data difference (shares outstanding) |
<!-- END planted-orders -->

### Desk rollout gates

A desk moves to *advisory* (traders see the new engine's result; the legacy engine still decides) once enough of its
orders have been seen in shadow and none of its disagreements is unexplained, and to *enforcing* once compliance has
signed off every category of disagreement on the desk and latency is within budget.

<!-- BEGIN rollout -->
| Desk | Orders seen in shadow | Disagreements | Unexplained | Eligible stage | After the cause is documented |
| --- | --- | --- | --- | --- | --- |
| credit | 692 | 5 | 3 | shadow | enforcing |
| eu_equity | 2,396 | 25 | 0 | enforcing | enforcing |
| india_equity | 1,077 | 8 | 0 | enforcing | enforcing |
| macro | 138 | 3 | 0 | enforcing | enforcing |
| quant | 3,963 | 6 | 0 | enforcing | enforcing |
| us_equity | 1,669 | 6 | 0 | enforcing | enforcing |
<!-- END rollout -->

### Restricted-list control test

<!-- BEGIN controls -->
| Engine | Probe orders | Stopped by the restricted-list rule | Gaps |
| --- | --- | --- | --- |
| legacy | 3,896 | 1,336 | 2,560 (adr 512, option 1,024, convertible 512, cds 512) |
| new | 3,896 | 3,896 | 0 (none) |

The detective test found 4 fills in restricted issuers in the legacy history, all through instruments other than the equity: adr, cds, convertible, option.
<!-- END controls -->

### Backtesting a rule change

Each order is re-checked under the proposed rulebook against the positions the firm actually had, so the impact is
first-order: it shows which orders a change would have stopped, not how the portfolio would have evolved.

<!-- BEGIN backtests -->
**GEF single-issuer limit (% of NAV)** (`GEF-ISSUER-10`)

| Limit | Orders checked | Orders that would change | Of which traded | Notional affected (USD) |
| --- | --- | --- | --- | --- |
| 10% | 3,202 | 0 | 0 | 0 |
| 8% | 3,202 | 1 | 1 | 90,198,326 |
| 6% | 3,202 | 1 | 1 | 90,198,326 |
| 5% | 3,202 | 1 | 1 | 90,198,326 |
| 4% | 3,202 | 54 | 54 | 967,571,532 |
| 3.5% | 3,202 | 189 | 189 | 2,719,752,325 |

**Single-order notional limit (USD)** (`FIRM-FAT-FINGER`)

| Limit | Orders checked | Orders that would change | Of which traded | Notional affected (USD) |
| --- | --- | --- | --- | --- |
| 250,000,000 | 9,935 | 0 | 0 | 0 |
| 100,000,000 | 9,935 | 0 | 0 | 0 |
| 50,000,000 | 9,935 | 4 | 1 | 281,824,118 |
| 25,000,000 | 9,935 | 4 | 1 | 281,824,118 |
| 10,000,000 | 9,935 | 2579 | 2576 | 39,540,072,173 |
<!-- END backtests -->

### Drafting rules from offering documents

A drafter proposes a rule for each clause, or declines when the clause cannot be checked before a trade. Drafts are
judged by behaviour: probe orders 0.05 percentage points either side of each limit, on both sides of each effective
date, for every fund in and out of scope and inside and outside each exclusion. Six deliberately faulty drafters show
what the evaluation catches; a seventh differs only in form and passes.

<!-- BEGIN drafting -->
20 clauses: 16 can be checked before a trade, 4 cannot and must be declined.

| Drafter | Correct by behaviour | Field-by-field match | Clauses it got wrong |
| --- | --- | --- | --- |
| reference | 20/20 | 100% | none |
| reads 10% as 0.1% | 7/20 | 35% | C01, C02, C04, C05, C06, C07, C08, C09, C10, C12, C14, C15, C16 |
| drops exclusions | 18/20 | 90% | C04, C16 |
| uses the document's funds | 19/20 | 90% | C10 |
| ignores effective dates | 18/20 | 90% | C08, C09 |
| always blocks | 19/20 | 95% | C07 |
| never declines | 16/20 | 80% | N01, N02, N03, N04 |
| lists every fund instead of all funds (harmless difference) | 20/20 | 95% | none |
<!-- END drafting -->

### Latency

<!-- BEGIN latency -->
| p50 | p95 | p99 | max |
| --- | --- | --- | --- |
| 0.081 ms | 0.176 ms | 0.244 ms | 6.209 ms |

Measured over every order in the replay, single-threaded, Python 3.13.18 on 2 CPUs. These are timings of this reference implementation on one machine, not a production latency claim.
<!-- END latency -->

## Code

`src/icp/pretrade/`: `rules.py` (schema and rulebook), `lists.py`, `engine.py`, `shadow.py`, `rollout.py`,
`backtest.py`, `controls.py`, `drafting.py`. Tests: `tests/test_rules.py`, `test_engine.py`, `test_lists.py`,
`test_shadow.py`, `test_drafting.py`.
