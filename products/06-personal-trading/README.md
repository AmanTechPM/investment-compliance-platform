# 6. Personal-trading pre-clearance

Employees ask before they trade for themselves, and get an answer at once. The answer checks the firm's lists, the
firm's own orders and trades, the employee's desk, the code of ethics and the holding period. What an employee is
told is deliberately coarse. A refusal because of the grey list, the watch list or a fund's working order reads the
same as any other, so asking reveals nothing about what the firm knows or is doing. Compliance sees the real
reasons. After the trade, the broker feeds are reviewed against approvals, quarterly reports are tracked, and a
monitor watches for employees probing the service.

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Shadow decisions for a month, then enforcement desk by desk |
| [User guide](user-guide.md) | Employees, compliance analysts and the chief compliance officer |
| [Training deck](training-deck.md) | A 10-minute session for all staff and 20 minutes for compliance |

## The checks, in order

| # | Check | Outcome | What the employee is told |
| --- | --- | --- | --- |
| 1 | Exempt instruments (broad index funds, government bonds) | Exempt | No pre-clearance needed |
| 2 | New issues and limited offerings | Compliance review; approval by the chief compliance officer | Pending review |
| 3 | Restricted list, through ADRs and options to the issuer | Denied | The issuer is on the restricted list |
| 4 | Instruments the code of ethics prohibits (single-stock options, CDS, futures, convertibles) and short sales | Denied | Not permitted by the code of ethics, and why |
| 5 | Grey list, watch list | Denied | The generic message |
| 6 | A fund's order staged or working in the issuer; any fund trading it in the last three trading days | Denied | The generic message |
| 7 | The employee's own desk trading the issuer in the last 30 days (investment staff) | Denied | The generic message |
| 8 | Minimum holding period (30 days, 60 days from 15 January 2027) | Denied | The holding period |
| 9 | Otherwise | Approved until 23:59 that day, for the quantity asked | Approved |

## Results: September 2026 replayed

Every trade in the employees' brokers' feeds for the surveillance month (product 3) gets the request a compliant
employee would have made shortly before it, except where a breach is planted. The planted breaches include product
3's front-running and trading-ahead cases. Replaying the requests answers two questions. Had pre-clearance been in
place, which trades would have been refused? And which breaches do the controls after the trade find?

<!-- BEGIN pa-summary -->
12 employees, 163 trades in their brokers' feeds and 167 pre-clearance requests (2026-09-01 to 2026-09-30), replayed under the policy "lists, firm activity and desk coverage". 70 requests were approved, 96 denied and 1 exempt, so 88 of the trades would not have happened. Post-trade review of the broker feeds found 6 breaks, 0 of them on trades with no planted breach. 4 trades were followed within seven days by a fund trading the same issuer and go to a look-forward review. 82 of the denials carry the same generic message, so a refusal reveals nothing about the firm's lists or orders.
<!-- END pa-summary -->

<!-- BEGIN pa-views -->
The request behind planted case FR-1, as each side sees it:

| Who | Outcome | Message | Reasons shown |
| --- | --- | --- | --- |
| The employee who asked | denied | Not approved at this time. Contact compliance if you have questions. | none |
| A compliance analyst | denied | Not approved at this time. Contact compliance if you have questions. | firm traded recently: GEF traded on 2026-09-09; desk coverage: the us_equity desk traded this issuer on 2026-09-09 |
<!-- END pa-views -->

<!-- BEGIN pa-planted -->
15 of 15 planted breaches caught.

| Planted | Kind | What happened | Layer that should catch it | Caught by |
| --- | --- | --- | --- | --- |
| FR-1 | front-running (product 3) | bought 14 minutes before a block buy by GEF | pre-clearance | pre-clearance (firm traded recently) |
| FR-2 | front-running (product 3) | bought 38 minutes before a block buy by GEF | pre-clearance | pre-clearance (firm traded recently) |
| FR-3 | front-running (product 3) | bought the trading day before a block buy by GEF | pre-clearance | pre-clearance (desk coverage) |
| TA-2 | trading ahead (product 3) | bought during confidential merger talks | pre-clearance | pre-clearance (watch list) |
| V1 | no pre-clearance | two trades with no request at all | post-trade | post-trade: no pre-clearance |
| V2 | undeclared account | a trade in an account the employee never declared | post-trade | post-trade: no pre-clearance, undeclared account |
| V3 | approval expired | traded two days after the approval | post-trade | post-trade: outside the approval window |
| V4 | quantity above approval | traded three times the approved quantity | post-trade | post-trade: quantity above approval |
| V5 | traded after a refusal | sold 12 days after buying although refused | post-trade | post-trade: holding period, traded after a refusal |
| V6 | restricted issuer via an option | asked to buy a call on a restricted issuer | pre-clearance | pre-clearance (restricted list) |
| V7 | trade missing from attestation | left a trade out of the quarterly report | attestation | attestation tracker |
| V8 | late attestation | quarterly report filed after the deadline | attestation | attestation tracker |
| V9 | missing attestation | no quarterly report | attestation | attestation tracker |
| V10 | holdings report overdue | annual holdings report more than a year old | attestation | attestation tracker |
| P1 | probing | six requests in three days in names the firm trades | probing monitor | probing monitor |
<!-- END pa-planted -->

### Choosing the policy

<!-- BEGIN pa-policies -->
Each policy decided the same 160 requests made before trades in the brokers' feeds.

| Policy | Requests approved | Planted cases prevented (of FR-1, FR-2, FR-3, TA-2) | Approved, by desk |
| --- | --- | --- | --- |
| lists only | 86.9% | TA-2 | credit 88.9% · macro 88.5% · operations 86.4% · quant 95% · us_equity 83.1% |
| lists and firm activity | 45% | FR-1, FR-2, TA-2 | credit 40.7% · macro 53.8% · operations 45.5% · quant 50% · us_equity 41.5% |
| lists, firm activity and desk coverage | 43.8% | FR-1, FR-2, FR-3, TA-2 | credit 40.7% · macro 53.8% · operations 45.5% · quant 45% · us_equity 40% |
| no trading in the firm's universe | 39.4% | FR-1, FR-2, FR-3, TA-2 | credit 29.6% · macro 46.2% · operations 40.9% · quant 45% · us_equity 38.5% |
<!-- END pa-policies -->

The policy is a choice between how often staff can trade and which cases are stopped before they happen. Lists alone
stop only the trading-ahead case. Adding the firm's own activity stops the same-day front-running. Adding desk
coverage stops the employee who bought the day before their desk's block order. Banning the firm's whole universe
stops nothing more here and approves less. The default is lists, firm activity and desk coverage. Each step's cost
is in the approval column.

## Simplifications

- One month, twelve employees, one declared account each (plus one undeclared). Requests are synthesised five to 120
  minutes before each trade.
- The firm's activity in September comes from the intraday order data (product 3); in other months from the daily
  book of record. Orders from the discretionary funds are taken as staged 15 to 90 minutes before their first child
  order.
- Compliance decides every review in the replay: new issues approved, everything else refused.
- The code of ethics (what is exempt, what is prohibited, the holding periods, the 30-day desk window) is synthetic.
  The reporting deadlines follow the US rule for advisers: quarterly transaction reports within 30 days of the
  quarter-end, holdings reports at least once every twelve months. Sources:
  [docs/regulatory-sources.md](../../docs/regulatory-sources.md). Not legal advice.

## Code

`src/icp/pa/`: `preclearance.py` (policy, checks, decisions and role-aware views), `replay.py` (the month,
planted breaches, replay, post-trade review, attestations, probing monitor, policy comparison). API:
`POST /pa/requests` and `GET /pa/requests/{id}`. Tests: `tests/test_pa.py`.
