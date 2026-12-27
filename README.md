# Investment compliance platform

[![CI](../../actions/workflows/ci.yml/badge.svg)](../../actions/workflows/ci.yml)
[![Security](../../actions/workflows/security.yml/badge.svg)](../../actions/workflows/security.yml)

Six compliance technology products built on one synthetic investment firm, each shipped with the evidence a
compliance team needs before it relies on a control:

1. **[Pre-trade compliance and restricted lists](products/01-pre-trade-compliance/)**: rules as code, a restricted,
   watch and grey list that looks through ADRs, options, convertibles and CDS, and a shadow mode that explains every
   disagreement with the engine it replaces before any desk is switched over.
2. **[Ownership, short-position and position-limit monitor](products/02-disclosure-monitor/)**: US 13D/13G, EU and
   UK short selling, India's takeover code and foreign-investor limit, and futures position limits, with deadlines on
   the right calendars, a test of two shares-outstanding vendors against the truth, and headroom checks before trading.
3. **[Trade surveillance with a model-testing harness](products/03-trade-surveillance/)**: six detectors and a
   harness that measures them: recall on planted cases, threshold sweeps, below-the-line testing, tuning within the
   team's alert capacity, feed-completeness checks and outage experiments.
4. **[Regulatory reporting factory](products/04-regulatory-reporting/)**: UK transaction reports and Form 13F built
   with lineage, then reconciled, monitored and checked for timeliness. Last quarter is replayed with planted defects
   to show which control finds each one, and when, and back-reporting and the regulator's notification are drafted.
5. **[Regulatory change radar](products/05-regulatory-change-radar/)**: publications screened against the firm's
   entities, mapped to its controls and threaded, so that an extension replaces the date it extends. A change counts
   as ready only when a requirement test passes against the platform's code.
6. **[Personal-trading pre-clearance](products/06-personal-trading/)**: instant decisions that use the lists and
   the funds' own orders without revealing either, then review of broker feeds, attestation tracking and a probing
   monitor. A month is replayed to show what each policy would have prevented.

A seventh part, **[strategy and build-or-buy](products/07-strategy/)**, turns the evidence from all six into
decisions. A [strategy memo](products/07-strategy/strategy-memo.md) is backed by a model that scores build, buy and
hybrid options on that measured evidence and on assumptions kept separate from it. The model shows how far the
assumptions would have to move before a call flips, and checks the staffing plan against the change radar's
regulatory dates.

AI is used where it can be checked. Rules drafted from offering documents are judged by what they do on probe
orders. Alert summaries are checked number by number. A model reading regulatory publications may only report dates
that are written in them. None of them ever acts on its own.

> **Synthetic data only.** Every issuer, fund, person and number is invented; identifiers use the never-issued `ZZ`
> ISIN prefix and `.example` domains. Regulatory rules are paraphrased and simplified, with sources in
> [docs/regulatory-sources.md](docs/regulatory-sources.md). **Nothing here is legal advice.**

## Results

Every number below is generated from `reports/*.json` by `icp report`, and CI fails if a table and its report
disagree. The reports come from `icp bench` and are reproducible: `icp bench --check` re-runs everything and fails if
any figure other than latency changes.

<!-- BEGIN scenario -->
Synthetic firm, seed 7: 100 issuers, 141 instruments, 8 funds, 16 rules, and 9,935 orders over 86 trading days (2026-07-01 to 2026-10-30).
<!-- END scenario -->

### 1. Pre-trade compliance: shadow mode before cutover

The live (legacy) engine's decisions are replayed, and the new engine checks the same orders on the same positions.
Each disagreement is explained by switching on the documented differences between the engines one at a time.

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

Planted orders, and what shadow mode made of them:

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

The three unexplained disagreements are the point of shadow mode: the legacy engine applied the credit fund's 5% limit
before its effective date, which nobody had written down. Until the cause is documented, the credit desk stays in
shadow; the other desks can move on.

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

Daily control test of the restricted list, with a probe order in every instrument of every restricted issuer:

<!-- BEGIN controls -->
| Engine | Probe orders | Stopped by the restricted-list rule | Gaps |
| --- | --- | --- | --- |
| legacy | 3,896 | 1,336 | 2,560 (adr 512, option 1,024, convertible 512, cds 512) |
| new | 3,896 | 3,896 | 0 (none) |

The detective test found 4 fills in restricted issuers in the legacy history, all through instruments other than the equity: adr, cds, convertible, option.
<!-- END controls -->

Rules drafted from offering-document clauses, judged by behaviour on boundary probes rather than field by field:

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

### 2. Disclosure and position limits

<!-- BEGIN obligations -->
33 obligations (UK SSR 4, EU SSR 17, India SAST 2, India FPI limit 2, US 13G 4, Position limits 2, US 13D 2).

| Date | Regime | Obligation | Issuer | Holding | Deadline | Cause |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-07-06 | UK SSR | notification | UK02 | 0.21% | 2026-07-07 15:30 BST | trade |
| 2026-07-13 | EU SSR | notification | EU03 | 0.10% | 2026-07-14 15:30 CEST | trade |
| 2026-07-13 | UK SSR | notification | UK02 | 0.37% | 2026-07-14 23:59 BST | trade |
| 2026-07-15 | India SAST | Reg 29(1) disclosure | IN04 | 5.00% | 2026-07-17 23:59 IST | trade |
| 2026-07-15 | UK SSR | notification | UK02 | 0.42% | 2026-07-16 23:59 BST | trade |
| 2026-07-20 | UK SSR | notification | UK02 | 0.55% | 2026-07-21 23:59 BST | trade |
| 2026-07-31 | EU SSR | notification | EU03 | 0.20% | 2026-08-03 15:30 CEST | trade |
| 2026-08-10 | India FPI limit | limit breach: divest or reclassify | IN07 | 10.06% | 2026-08-18 23:59 IST | trade |
| 2026-08-13 | EU SSR | notification | EU03 | 0.30% | 2026-08-14 15:30 CEST | trade |
| 2026-08-17 | India FPI limit | breach resolved | IN07 | 9.80% |  | trade |
| 2026-08-20 | India SAST | Reg 29(2) disclosure | IN04 | 7.02% | 2026-08-24 23:59 IST | trade |
| 2026-08-25 | EU SSR | notification | EU03 | 0.41% | 2026-08-26 15:30 CEST | trade |
| 2026-08-31 | US 13G | amendment | US17 | 10.30% | 2026-09-08 22:00 EDT | trade |
| 2026-09-08 | Position limits | spot month SWH-U26 limit breach | SWH | 626 contracts | 2026-09-08 23:59 EDT | trade |
| 2026-09-10 | Position limits | breach resolved | SWH | 321 contracts |  | trade |
| 2026-09-30 | US 13G | initial filing | US05 | 5.40% | 2026-11-16 22:00 EST | trade |
| 2026-09-30 | US 13G | initial filing | US29 | 5.16% | 2026-11-16 22:00 EST | corporate action |
| 2026-09-30 | US 13G | initial filing | US33 | 5.20% | 2026-11-16 22:00 EST | trade |
| 2026-10-05 | US 13D | initial filing | US23 | 5.30% | 2026-10-13 22:00 EDT | trade |
| 2026-10-26 | US 13D | amendment | US23 | 6.39% | 2026-10-28 22:00 EDT | trade |
<!-- END obligations -->

The same obligations computed from each source of shares outstanding, scored against the truth:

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

### 3. Trade surveillance

<!-- BEGIN surveillance-dataset -->
21 trading days, 20 US equities: 43,537 order events, 9,092 executions, 163,800 one-minute bars and 87 personal-account trades, with 19 planted cases (crosses 3, front_running 3, marking_close 3, spoofing 5, trading_ahead 2, wash 3), of which 6 sit close to the default thresholds.
<!-- END surveillance-dataset -->

At the default calibration:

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

Tuning within an alert budget, inside limits compliance sets (the search would otherwise overfit the planted cases):

<!-- BEGIN tuning -->
| Alert budget (month) | Alerts | Planted caught | Thresholds changed from the defaults | Missed |
| --- | --- | --- | --- | --- |
| 20 | 20 | 12/19 | spoofing 5 → 10, wash 2 → 3, marking_close 20 → 25, trading_ahead 1,000,000 → 250,000, crosses 10 → 15 | CX-3, FR-3, MC-3, SP-3, SP-4, SP-5, WS-3 |
| 30 | 25 | 16/19 | spoofing 5 → 10, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-3, SP-4, SP-5 |
| 40 | 36 | 17/19 | spoofing 5 → 8, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-4, SP-5 |
| 80 | 36 | 17/19 | spoofing 5 → 8, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | SP-4, SP-5 |
| 120 | 84 | 19/19 | spoofing 5 → 4.5, front_running 60 → 4,320, trading_ahead 1,000,000 → 250,000, crosses 10 → 5 | none |
<!-- END tuning -->

Outages, and whether the completeness check notices them:

<!-- BEGIN outages -->
| Outage | Planted cases lost | Completeness check flagged it | First exception |
| --- | --- | --- | --- |
| cancels lost on 22 Sep | SP-2, SP-3 | yes | 870 records missing |
| market data stops at 15:45 on 30 Sep | MC-1, MC-2 | yes | 300 records missing |
| one broker's statements missing from 15 Sep | FR-2 | yes | 1 record missing |
<!-- END outages -->

Alert summaries, checked against the evidence before an analyst sees them:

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

### 4. Regulatory reporting

<!-- BEGIN reporting-summary -->
Example Capital (UK) LLP (synthetic) had 2,425 reportable executions in UK and EU shares for funds EOF, GEF, QNT over 86 trading days (2026-07-01 to 2026-10-30). As the quarter ran, the pipeline produced 2,158 reports and the gateway accepted 2,158 in the end. The gateway rejected 100 for G-LEI-EXEC; the firm's own validation held 84 for V-CAPACITY. 267 executions were reported late and 290 were never reported.
<!-- END reporting-summary -->

<!-- BEGIN reporting-defects -->
The two controls the firm had found 2 of the 8 planted defects; with the factory's five added, 8 of 8 were found.

| Defect | What went wrong | Period | Executions affected | Found by (first date) | Days to first detection | Existing controls found it |
| --- | --- | --- | --- | --- | --- | --- |
| D1 | EOF's LEI replaced by the reporting entity's own LEI in the fund master | 2026-08-03 to 2026-08-14 | 84 | C1 2026-08-04, C3 2026-08-05, C6 2026-08-05 | 1 | yes |
| D2 | Short sales mapped to plain sales: the short-selling flag was dropped | 2026-09-01 to 2026-09-30 | 18 | C5 2026-09-02, C4 2026-09-03 | 1 | no |
| D3 | The batch for 20 August re-ran with new transaction references | 2026-08-20 | 23 | C5 2026-08-21, C3 2026-08-24 | 1 | no |
| D4 | UK venue mapped to off-venue (XOFF) after a venue table change | 2026-10-05 to 2026-10-16 | 155 | C5 2026-10-06, C4 2026-10-07 | 1 | no |
| D5 | Three EU-listed issuers missing from the scope table since a June data load | 2026-07-01 to 2026-10-30 | 290 | C3 2026-07-03 | 2 | no |
| D6 | Execution times written in local time but labelled UTC | 2026-07-20 to 2026-07-31 | 249 | C5 2026-07-21, C4 2026-07-22 | 1 | no |
| D7 | The reporting entity's LEI lapsed: renewal missed | 2026-09-14 to 2026-09-17 | 100 | C7 2026-08-17, C2 2026-09-14, C3 2026-09-15, C6 2026-09-15 | -28 (before it began) | yes |
| D8 | Submission dates computed on the US federal calendar instead of the UK one | 2026-07-01 to 2026-10-30 | 90 | C3 2026-07-06, C6 2026-07-06 | 5 | no |

**C1** Firm's own validation before sending (existing) · **C2** Regulator gateway validation (existing) · **C3** Completeness reconciliation (T+2) · **C4** Accuracy reconciliation (T+2) · **C5** Distribution monitors · **C6** Timeliness check (UK calendar) · **C7** LEI renewal watch (30 days)
<!-- END reporting-defects -->

### 5. Regulatory change radar

Triage of twenty publications as of 22 December 2026. "ready" means the change's requirement tests pass against the
platform's code.

<!-- BEGIN radar-register -->
2 assessed, 1 monitor, 2 not applicable, 4 open, 4 ready, 3 routed.

| Items | Change | Status | Date | Time left | Owner | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| R09 | [SEC amends Form 13F](https://www.sec.gov/rules-regulations/staff-guidance/frequently-asked-questions-about-form-13f) | ready | effective 2023-01-03 | in force | Regulatory reporting | 1,234 shares at $10.555 are reported as $13,025 |
| R12 | [SEC shortens the US settlement cycle to T+1](https://www.sec.gov/news/press-release/2023-29) | routed | compliance 2024-05-28 |  | Operations (settlement) | outside compliance technology: settlement |
| R01 | [SEC adopts amendments to beneficial ownership reporting on Schedules 13D and 13G](https://www.sec.gov/files/33-11253-fact-sheet.pdf) | ready | compliance 2024-09-30 | in force | Disclosure monitor; Pre-trade compliance | 6% at the 30 Sep 2026 quarter-end: initial filing due 16 Nov 2026 22:00 EST; crossed 5% on 2 Sep 2026: initial filing due 10 Sep 2026 22:00 EDT |
| R16 | [Digital Operational Resilience Act: Regulation (EU) 2022/2554](https://eur-lex.europa.eu/eli/reg/2022/2554/oj) | routed | effective 2025-01-17 |  | Technology risk | outside compliance technology: operational-resilience |
| R06, S05 | [PS26/5: Changes to the UK short selling regime](https://www.fca.org.uk/publications/policy-statements/ps26-5-changes-uk-short-selling-regime) | ready | effective 2026-07-13 | in force | Disclosure monitor; Pre-trade compliance | 0.6% net short on 10 Jul 2026: notify by 13 Jul 2026 15:30 BST, published; on 13 Jul 2026: notify by 14 Jul 2026 23:59 BST, not published |
| R15 | [SEC extends the compliance dates for Treasury clearing](https://public-inspection.federalregister.gov/2025-03351.pdf) | not applicable | compliance 2026-12-31 |  |  | the firm does not trade US Treasury securities or Treasury repo |
| S03 | [Internal decision: front-running surveillance to look back to the previous trading day](https://intranet.example/surveillance/front-running-review) | open | effective 2027-01-04 | 13 days | Trade surveillance | requirement test fails: the front-running detector looks back 60 minutes and has no trading-day look-back: this needs a code change, not a new threshold |
| S02 | [Internal policy: minimum holding period for personal trades raised to 60 days](https://intranet.example/policies/code-of-ethics) | ready | effective 2027-01-15 | 24 days | Personal trading | holding period 30 days on 14 Jan 2027 and 60 days from 15 Jan 2027 |
| S01 | [Internal policy: firm-wide ownership limit lowered to 12%](https://intranet.example/policies/ownership-limit) | open | effective 2027-02-01 | 41 days | Pre-trade compliance | requirement test fails: firm-wide ownership limit in force on 1 Feb 2027: 14.9% |
| S04 | [Synthetic jurisdiction ZZ adopts a short position disclosure rule](https://regulator.example/zz/short-positions) | not applicable | effective 2027-03-01 |  |  | the firm has no regulated presence in ZZ |
| R13 | [Draft statutory instrument to make T+1 the UK standard settlement cycle](https://www.gov.uk/government/publications/accelerated-settlement-t1) | routed | effective 2027-10-11 |  | Operations (settlement) | outside compliance technology: settlement |
| R02, R03, R04 | [SEC extends the Form SHO exemption to 2028](https://public-inspection.federalregister.gov/2025-22158.pdf) | open | compliance 2028-01-02 | 376 days | Compliance technology (unassigned) | no control covers short-position-reporting (US) |
| R10, R11 | [PS26/15: Improving the UK transaction reporting regime](https://www.fca.org.uk/publications/policy-statements/ps26-15-improving-uk-transaction-reporting-regime) | open | compliance 2028-04-03 | 468 days | Regulatory reporting | requirement test fails: on 3 Apr 2028 a share traded only on EU venues is still reportable |
| R07 | [Market Watch 79: surveillance failures and testing of front-running models](https://www.fca.org.uk/publications/newsletters/market-watch-79) | assessed |  |  | Trade surveillance | the harness sweeps the front-running threshold, samples alerts just below it, finds data gaps and replays outages |
| R08 | [Market Watch 86: alert calibration testing](https://www.fca.org.uk/publications/newsletters/market-watch-86) | assessed |  |  | Trade surveillance | the harness sweeps and samples below the main threshold of all 6 detectors |
| S06 | [Conference keynote on the future of market surveillance](https://conference.example/keynote) | monitor |  |  |  | a speech sets no requirement |
<!-- END radar-register -->

### 6. Personal-trading pre-clearance

<!-- BEGIN pa-summary -->
12 employees, 163 trades in their brokers' feeds and 167 pre-clearance requests (2026-09-01 to 2026-09-30), replayed under the policy "lists, firm activity and desk coverage". 70 requests were approved, 96 denied and 1 exempt, so 88 of the trades would not have happened. Post-trade review of the broker feeds found 6 breaks, 0 of them on trades with no planted breach. 4 trades were followed within seven days by a fund trading the same issuer and go to a look-forward review. 82 of the denials carry the same generic message, so a refusal reveals nothing about the firm's lists or orders.
<!-- END pa-summary -->

<!-- BEGIN pa-policies -->
Each policy decided the same 160 requests made before trades in the brokers' feeds.

| Policy | Requests approved | Planted cases prevented (of FR-1, FR-2, FR-3, TA-2) | Approved, by desk |
| --- | --- | --- | --- |
| lists only | 86.9% | TA-2 | credit 88.9% · macro 88.5% · operations 86.4% · quant 95% · us_equity 83.1% |
| lists and firm activity | 45% | FR-1, FR-2, TA-2 | credit 40.7% · macro 53.8% · operations 45.5% · quant 50% · us_equity 41.5% |
| lists, firm activity and desk coverage | 43.8% | FR-1, FR-2, FR-3, TA-2 | credit 40.7% · macro 53.8% · operations 45.5% · quant 45% · us_equity 40% |
| no trading in the firm's universe | 39.4% | FR-1, FR-2, FR-3, TA-2 | credit 29.6% · macro 46.2% · operations 40.9% · quant 45% · us_equity 38.5% |
<!-- END pa-policies -->

### 7. Strategy and build-or-buy

Each area's options are first held to a control standard on measured evidence. The eligible ones are then scored on
cost, coverage, agility, time, confidentiality and exit, which are stated assumptions in
[strategy.toml](src/icp/data/strategy.toml), not quotes.

<!-- BEGIN strategy-decisions -->
| Area | Recommended | Runner-up | Wins across weight draws | Recommended still wins up to this cost |
| --- | --- | --- | --- | --- |
| 1. Pre-trade compliance engine | Build: the new engine (product 1) | none eligible | build 100% | no eligible alternative |
| 2. Shares-outstanding data for the disclosure monitor | One vendor (B) plus our corporate-actions calendar | Two vendors reconciled, our corporate-actions calendar and a review queue | one vendor + our calendar 88% · two vendors + our calendar 12% | 1.22× |
| 3. Trade surveillance | Build detectors, harness and case management (product 3) | Buy the package; calibrate it on our harness and add completeness checks | build 54% · buy + our harness 46% | 1.06× |
| 4. Regulatory reporting | Buy the engine; add our reconciliation, monitors, timeliness and LEI controls (product 4) | Build the engine, the submission link and the controls | buy engine + our controls 92% · build 8% | 2.70× |
| 5. Regulatory change management | Buy the feed; triage it in the radar with requirement tests (product 5) | none eligible | feed + our radar 100% | no eligible alternative |
| 6. Personal-trading pre-clearance | Buy the platform for broker feeds and attestations; build the decision service (product 6) | Build everything, including feed aggregation and attestation workflow | platform + our decision service 92% · build 8% | 1.73× |
<!-- END strategy-decisions -->

<!-- BEGIN strategy-portfolio -->
| Portfolio | 5-year cost (engineer-years) | Control standards met | Choices |
| --- | --- | --- | --- |
| Cheapest option in each area | 51.0 | 1 of 6 | 1. build, 2. one vendor, 3. buy, defaults, 4. buy an engine, 5. feed + spreadsheet, 6. buy a platform |
| Recommended | 63.1 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. buy engine + our controls, 5. feed + our radar, 6. platform + our decision service |
| Build wherever a build option exists | 69.9 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. build, 5. feed + our radar, 6. build |
<!-- END strategy-portfolio -->

## How it fits together

```mermaid
flowchart LR
    subgraph firm[Synthetic firm]
        ref[Reference data<br/>issuers, instruments, funds]
        mkt[Prices, corporate actions,<br/>two shares-outstanding vendors]
        hist[Four months of orders<br/>decided by the legacy engine]
        month[A month of intraday orders,<br/>executions, market data<br/>and broker feeds]
    end
    subgraph p1[1. Pre-trade]
        rules[Rulebook TOML] --> engine[Pre-trade engine]
        lists[Restricted, watch,<br/>grey lists] --> engine
        engine --> shadow[Shadow mode<br/>and attribution]
        drafting[Rule drafting<br/>and evaluation] -.proposes.-> rules
    end
    subgraph p2[2. Disclosure]
        monitor[Regimes and<br/>obligations] --> filings[Draft filings]
        monitor --> headroom[Headroom]
    end
    subgraph p3[3. Surveillance]
        detectors[Six detectors] --> alerts[Alerts and cases]
        harness[Testing harness] --> detectors
    end
    subgraph p4[4. Reporting]
        reports[Transaction reports<br/>and Form 13F] --> recon[Reconciliation, monitors,<br/>timeliness, LEI watch]
        recon --> remediation[Back-reporting and<br/>draft notifications]
    end
    subgraph p5[5. Change radar]
        inbox[Publications] --> triage[Screen, map, thread]
        triage --> tests[Requirement tests]
    end
    subgraph p6[6. Personal trading]
        preclear[Pre-clearance] --> review[Broker-feed review,<br/>attestations, probing]
    end
    subgraph p7[7. Strategy]
        model[Build-or-buy model] --> roadmap[Roadmap against<br/>radar dates]
    end
    p1 & p2 & p3 & p4 & p5 & p6 -.evidence.-> model
    tests -.dates.-> roadmap
    ref --> engine & monitor & detectors & reports
    mkt --> engine & monitor
    hist --> shadow & monitor & reports
    headroom -->|warn or block| engine
    month --> detectors & preclear
    lists --> preclear
    tests -.run against.-> engine & monitor & reports & detectors & preclear
    core[Entitlements, maker-checker approvals,<br/>hash-chained audit log] --- p1 & p2 & p3 & p4 & p5 & p6
```

More in [docs/architecture.md](docs/architecture.md) and [docs/decisions.md](docs/decisions.md).

## Quick start

Python 3.11 or later.

```bash
python -m venv .venv
. .venv/bin/activate     # on Windows: .venv\Scripts\activate
pip install -e ".[dev,serve]"

icp demo                 # a short tour of the six products and the strategy
icp bench                # run every benchmark and write reports/*.json
icp report               # regenerate the tables in the README files
icp rules validate       # validate the rulebook (or a file you pass)
icp serve                # the API at http://127.0.0.1:8000/docs
pytest --cov             # the test suite with coverage
make check               # lint, tests with coverage, README and rulebook checks, reproducible benchmarks
```

On your own machine the API believes the `X-User` and `X-Role` headers, so you can try the same order as a trader and
as a compliance officer (change `X-Role` to `compliance_officer`):

```bash
curl -s -X POST localhost:8000/pretrade/check -H 'X-User: t1' -H 'X-Role: trader' -H 'Content-Type: application/json' \
  -d '{"fund": "GEF", "symbol": "EU07", "side": "buy", "quantity": 1000, "trade_date": "2026-08-19"}'
```

The trader sees "Held for compliance review" and no rule name; a compliance officer sees that the issuer is on the
grey list. Personal-trading pre-clearance works the same way: an employee asking about a name the firm is trading is
told only "Not approved at this time", while compliance sees which fund traded it and when.

```bash
curl -s -X POST localhost:8000/pa/requests -H 'X-User: emp-02' -H 'X-Role: employee' -H 'Content-Type: application/json' \
  -d '{"account": "PA-02", "instrument": "US05", "side": "buy", "quantity": 100, "at": "2026-09-15T11:00:00"}'
```

### Running it as a service

With `ICP_AUTH_SECRET` set, the API ignores those headers and accepts only signed bearer tokens that name the user and
role and expire. Without a secret it refuses to listen on anything but this machine. With `ICP_AUDIT_FILE` set, every
decision and case action is written to an append-only, hash-chained file. On a restart the chain is verified, and the
alerts, cases and pre-clearance decisions are rebuilt from it.

```bash
export ICP_AUTH_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
export ICP_AUDIT_FILE=audit.jsonl
icp serve --host 0.0.0.0 &

TOKEN="$(icp token --user dan --role compliance_officer)"
curl -s localhost:8000/lists/grey -H "Authorization: Bearer $TOKEN"
```

### Using a language model (optional)

Nothing needs a model. To evaluate one on rule drafting, alert summaries and regulatory triage, point the platform
at any OpenAI-compatible endpoint and re-run the benchmarks; results are reported per model, next to the reference.

```bash
export ICP_LLM_BASE_URL=https://llm.example/v1 ICP_LLM_MODEL=example-model ICP_LLM_API_KEY="$LLM_KEY"
icp bench pretrade surveillance radar && icp report
```

## Repository layout

```text
src/icp/
  core/          calendars, entitlements, maker-checker approvals, hash-chained audit log, identifiers
  firm/          the synthetic firm: reference data, prices, shares outstanding, four months of history
  pretrade/      rules, lists, engine, shadow mode, rollout gates, backtests, control tests, rule drafting
  disclosure/    regimes, monitor, position limits, pre-trade headroom, draft filings
  surveillance/  intraday month, detectors, harness, cases, summaries
  reporting/     LEIs and instrument scope, transaction reports, the quarter's controls, remediation, Form 13F
  radar/         corpus, extraction and grounding, profile and control inventory, requirement tests, triage
  pa/            pre-clearance policy and decisions, the replayed month, post-trade review, attestations
  strategy/      evidence per build-or-buy option, the scoring model, robustness, the roadmap against radar dates
  ai/            OpenAI-compatible client
  api/           FastAPI app with role-aware views; signed-token authentication
  data/          rulebook.toml, mandate_clauses.toml, regulatory_items.toml, strategy.toml
  experiments.py benchmarks -> reports/*.json      report.py  reports -> README tables
products/        one folder per product: README, PRD, launch plan, user guide, training deck
docs/            architecture, decisions, data model, AI governance, regulatory sources, personas, metrics, roadmap
reports/         benchmark results (generated)
tests/           pytest suite
```

## Limitations

- **Synthetic, and simplified.** The regimes cover the core thresholds and deadlines, not every exemption, group
  rule or filing form. Real beneficial ownership also needs voting and investment power analysis, group formation,
  and cash-settled derivatives treatment that the model does not attempt.
- **Planted ground truth.** Recall on planted cases shows that the detectors find these patterns, not how much real
  abuse they would find. The planted cases were written by the same author as the detectors.
- **One process.** The audit chain can be kept on disk and the API's state is rebuilt from it, but one server process
  owns the file; several servers would need a database and write-once storage. The firm behind the API is synthetic:
  going live needs real order, market, vendor and broker feeds. Latency figures time this implementation on one
  machine.
- **Small corpora.** The change radar's twenty items and its reference extractor were written together, so the
  extractor's perfect score shows the pipeline works as specified, not how it would do on next month's publications.
  The reporting factory's reports carry a subset of the real fields, and the personal-trading month synthesises each
  employee's request from their trade.
- **No live model results.** The model-backed drafter, summary writer and regulatory extractor are implemented and
  tested against mocked endpoints. Every result above comes from the deterministic implementations.

## Disclaimers

Personal portfolio project. It is not affiliated with, endorsed by, or based on the systems of any firm. Regulatory
descriptions are simplified summaries for illustration and may be incomplete or out of date: **not legal advice.**

## License

[MIT](LICENSE)
