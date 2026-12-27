# 7. Strategy and build-or-buy

The six products show which controls work and how the firm knows. This part turns that evidence into choices: what
to build, what to buy, what to combine, and how many engineers it takes to meet every regulatory date on the change
radar. It is a written strategy backed by a model that anyone can rerun and argue with. The evidence in the model
is measured. The rest are stated assumptions, kept apart from the evidence, and the model reports how much they
would have to change before a recommendation flips.

| Document | For |
| --- | --- |
| [Strategy memo](strategy-memo.md) | The chief compliance officer: recommendations, costs, team, risks, decisions requested |
| [Build-or-buy method](build-or-buy-method.md) | Anyone checking or changing the model |
| [Vendor evaluation playbook](vendor-evaluation-playbook.md) | Running a shortlisted vendor on the firm's own evidence before buying |
| [Strategy deck](strategy-deck.md) | A 20-minute session with the chief compliance officer and the chief operating officer |

## How the model decides

1. **Control standard first.** Each area has a standard written in advance: every restricted-list probe stopped,
   no missed or false disclosure obligation, every clear planted case caught within the team's alert capacity, and
   so on. An option whose measured evidence misses the standard is not eligible, whatever it costs.
2. **Then a weighted score.** Effectiveness is measured. Cost, coverage, agility, time to value, confidentiality and
   exit are assumptions, each scored against the best option in the same area.
3. **Then robustness.** The weights are redrawn two thousand times around the stated ones, and the model counts how
   often each eligible option comes out on top. The break-even is how far the recommended option's cost could grow
   before the runner-up would win.

Candidate systems ("buy") are represented by configurations run on the same tests: a candidate pre-trade module that
looks through ADRs and listed options but not CDS or convertibles is run on the same restricted-list probes as the
legacy and new engines. A surveillance package at its default thresholds faces the same planted cases and the
same alert capacity. A reporting engine with only its own validation and the regulator's gateway is replayed against
the same planted defects. The candidates are invented to show the method. The
[playbook](vendor-evaluation-playbook.md) says how a real shortlisted system is put through the same tests.

<!-- BEGIN strategy-weights -->
| Criterion | Weight | Source |
| --- | --- | --- |
| effectiveness | 30% | measured by the products' benchmarks |
| cost | 20% | assumption in strategy.toml |
| coverage | 15% | assumption in strategy.toml |
| agility | 10% | assumption in strategy.toml |
| time | 10% | assumption in strategy.toml |
| confidentiality | 10% | assumption in strategy.toml |
| exit | 5% | assumption in strategy.toml |
<!-- END strategy-weights -->

## Results

### Decisions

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

Two areas are close calls. In surveillance, building and buying a package to calibrate on the firm's own harness
share the same evidence, because the package is represented by the firm's own detectors. The weights split between
them almost evenly, so the memo recommends deciding after a proof of concept on the harness, not on assumptions. In
disclosure data, the corporate-actions calendar does most of the work. A second vendor is insurance for when the
calendar misses an event, and the model rarely finds the insurance worth its licence.

### The options, the evidence and the scores

<!-- BEGIN strategy-scorecard -->
Control standards (an option that misses its standard is not eligible, whatever it costs):

- **Pre-trade compliance engine**: every restricted-list probe stopped, in every instrument of the issuer.
- **Shares-outstanding data for the disclosure monitor**: no missed or false obligation in the quarter.
- **Trade surveillance**: every clear planted case caught within the team's 40 alerts a month, and every data outage flagged.
- **Regulatory reporting**: every planted defect found within seven days of starting.
- **Regulatory change management**: every thread found, no duplicate rows, no open item that looks overdue when it is not.
- **Personal-trading pre-clearance**: all four planted front-running and trading-ahead cases refused before the trade.

| Area | Option | Measured evidence | Meets the standard | 5-year cost (engineer-years) | Months to live | Days to make a change | Coverage (1-5) | Score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1. Pre-trade compliance engine | Keep the legacy engine | stopped 1,336 of 3,896 probes; open: adr, cds, convertible, option; 4 fills in restricted issuers last quarter | **no** | 9.5 | 0 | 30 | 2 | 0.579 |
| 1. Pre-trade compliance engine | Buy a compliance module for the order management system (candidate looks through ADRs and listed options only) | stopped 2,872 of 3,896 probes; open: cds, convertible | **no** | 10.0 | 9 | 60 | 5 | 0.624 |
| 1. Pre-trade compliance engine | Build: the new engine (product 1) | stopped 3,896 of 3,896 probes; open: none | yes | 8.5 | 12 | 2 | 4 | 0.878 ✓ |
| 2. Shares-outstanding data for the disclosure monitor | One vendor's data as delivered (vendor B) | 1 missed, 5 false, 0 for review of 33 obligations | **no** | 5.8 | 3 | 30 | 4 | 0.822 |
| 2. Shares-outstanding data for the disclosure monitor | One vendor (B) plus our corporate-actions calendar | 0 missed, 0 false, 0 for review of 33 obligations; if the calendar misses an event: 1 missed, 5 false, 0 for review | yes | 7.6 | 5 | 5 | 4 | 0.852 ✓ |
| 2. Shares-outstanding data for the disclosure monitor | Two vendors reconciled, our corporate-actions calendar and a review queue | 0 missed, 0 false, 1 for review of 33 obligations; if the calendar misses an event: 1 missed, 1 false, 5 for review | yes | 11.0 | 6 | 5 | 4 | 0.824 |
| 3. Trade surveillance | Buy a surveillance package and run it at its default thresholds | 73 alerts a month for a team that can review 40; 16 of 19 planted cases; 0 of 3 data outages flagged | **no** | 11.0 | 6 | 60 | 5 | 0.598 |
| 3. Trade surveillance | Buy the package; calibrate it on our harness and add completeness checks | 36 alerts a month for a team that can review 40; 17 of 19 planted cases; 3 of 3 data outages flagged | yes | 14.0 | 8 | 20 | 5 | 0.774 |
| 3. Trade surveillance | Build detectors, harness and case management (product 3) | 36 alerts a month for a team that can review 40; 17 of 19 planted cases; 3 of 3 data outages flagged | yes | 14.5 | 18 | 5 | 2 | 0.783 ✓ |
| 4. Regulatory reporting | Buy a reporting engine; rely on its validation and the regulator's gateway | the engine's validation and the gateway found 2 of 8 planted defects, 2 within 2 days | **no** | 11.0 | 6 | 30 | 5 | 0.612 |
| 4. Regulatory reporting | Buy the engine; add our reconciliation, monitors, timeliness and LEI controls (product 4) | the seven controls found 8 of 8 planted defects, 7 within 2 days | yes | 15.0 | 9 | 5 | 5 | 0.828 ✓ |
| 4. Regulatory reporting | Build the engine, the submission link and the controls | the seven controls found 8 of 8 planted defects, 7 within 2 days | yes | 20.5 | 18 | 5 | 2 | 0.736 |
| 5. Regulatory change management | Buy a regulatory content feed; track changes in a spreadsheet | threads recall 0.00; 4 duplicate rows; 2 open items that look overdue | **no** | 7.7 | 2 | 20 | 5 | 0.775 |
| 5. Regulatory change management | Buy the feed; triage it in the radar with requirement tests (product 5) | threads recall 1.00; 0 duplicate rows; 0 open items that look overdue | yes | 7.8 | 5 | 3 | 5 | 0.937 ✓ |
| 6. Personal-trading pre-clearance | Buy an employee-compliance platform (pre-clearance against the lists only) | prevents 1 of 4 (TA-2); approves 86.9% of requests | **no** | 7.0 | 4 | 30 | 5 | 0.615 |
| 6. Personal-trading pre-clearance | Buy the platform for broker feeds and attestations; build the decision service (product 6) | prevents 4 of 4 (FR-1, FR-2, FR-3, TA-2); approves 43.8% of requests | yes | 9.7 | 7 | 3 | 5 | 0.862 ✓ |
| 6. Personal-trading pre-clearance | Build everything, including feed aggregation and attestation workflow | prevents 4 of 4 (FR-1, FR-2, FR-3, TA-2); approves 43.8% of requests | yes | 11.0 | 14 | 3 | 3 | 0.801 |
<!-- END strategy-scorecard -->

### Portfolios

<!-- BEGIN strategy-portfolio -->
| Portfolio | 5-year cost (engineer-years) | Control standards met | Choices |
| --- | --- | --- | --- |
| Cheapest option in each area | 51.0 | 1 of 6 | 1. build, 2. one vendor, 3. buy, defaults, 4. buy an engine, 5. feed + spreadsheet, 6. buy a platform |
| Recommended | 63.1 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. buy engine + our controls, 5. feed + our radar, 6. platform + our decision service |
| Build wherever a build option exists | 69.9 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. build, 5. feed + our radar, 6. build |
<!-- END strategy-portfolio -->

The cheapest choice in every area fails most of the control standards. The difference in cost between that
portfolio and the recommended one is the price of controls that work. Building wherever possible costs more again
and meets no more standards.

### Roadmap: the team against the radar's dates

<!-- BEGIN strategy-roadmap -->
| Engineers on change work | Dated items on time | Late (and could have been on time) | Backlog done | Done by 2027-12-31 |
| --- | --- | --- | --- | --- |
| 2 | 3 of 4 | none | 2028-04-28 | no |
| 3 | 3 of 4 | none | 2027-11-26 | yes |
| 4 | 3 of 4 | none | 2027-08-20 | yes |
| 5 | 3 of 4 | none | 2027-07-16 | yes |
| 6 | 3 of 4 | none | 2027-06-11 | yes |
| 8 | 3 of 4 | none | 2027-05-07 | yes |

Too late for any team, starting 2026-12-28: W01 Front-running look-back to the previous trading day (due 2027-01-04, earliest possible finish 2027-01-08). It needs a new date or an interim control.

The smallest team that meets every date that can still be met and finishes by 2027-12-31: **3 engineers** (only dates were the test: 2).
<!-- END strategy-roadmap -->

<!-- BEGIN strategy-plan -->
With 3 engineers:

| Item | Work | Product | Radar item | Engineer-weeks | Due | Starts | Done |  |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| W02 | Firm-wide ownership limit of 12% | 1 | S01 | 1 | 2027-02-01 | 2026-12-28 | 2027-01-01 |  |
| W01 | Front-running look-back to the previous trading day | 3 | S03 | 3 | 2027-01-04 | 2026-12-28 | 2027-01-08 | too late for any team |
| W05 | Pre-trade engine on the order management system path, desk by desk | 1 |  | 26 |  | 2027-01-04 | 2027-03-05 |  |
| W06 | Reporting factory controls live: reconciliation, monitors, timeliness, LEI watch | 4 |  | 16 |  | 2027-03-08 | 2027-04-16 |  |
| W03 | Form SHO monthly short-position report (new control) | 2 | R02 | 20 | 2028-01-02 | 2027-04-12 | 2027-05-28 |  |
| W04 | UK transaction reporting under PS26/15: data mapping, scope and controls (the engine's vendor ships the format) | 4 | R10 | 16 | 2028-04-03 | 2027-05-31 | 2027-07-09 |  |
| W07 | Corporate-actions calendar and vendor reconciliation in production | 2 |  | 10 |  | 2027-07-05 | 2027-08-06 |  |
| W08 | Personal-trading decision service: declared accounts, broker feeds, shadow month | 6 |  | 14 |  | 2027-07-12 | 2027-09-03 |  |
| W09 | Surveillance calibrated on the harness; completeness checks live | 3 |  | 8 |  | 2027-08-30 | 2027-09-24 |  |
| W10 | Radar backfill and a parallel quarter | 5 |  | 6 |  | 2027-09-06 | 2027-10-08 |  |
| W11 | EMIR and fund reporting reconciled on the factory pattern | 4 |  | 12 |  | 2027-09-27 | 2027-10-29 |  |
| W12 | Model-backed regulatory extractor measured on the corpus | 5 |  | 4 |  | 2027-11-01 | 2027-11-26 |  |
<!-- END strategy-plan -->

The front-running look-back cannot be ready by 4 January 2027 with any team: the radar gave it 13 days, over the
holidays. The memo asks for an interim manual check of previous-day trades from that date and a new effective date
for the detector change.

## Simplifications

- The assumptions are illustrative: costs in engineer-years (licences converted to the same unit), months, days to
  make a change, coverage, confidentiality and exit. They are not market prices or vendor quotes.
- Effectiveness comes from one synthetic quarter or month per product. Where hybrid and build share a stand-in,
  their evidence is identical by construction.
- The score is a weighted sum, so a strength on one criterion can offset a weakness on another; the control
  standard is there so that it cannot offset a control that does not work.
- The roadmap schedules whole engineers by the week, with no holidays, dependencies or ramp-up time.

## Code

`src/icp/strategy/`: `evidence.py` (measured evidence per option, including running the candidate pre-trade module
on the probes), `model.py` (standards, scores, rankings, weight draws, break-even, portfolios), `roadmap.py` (the
weekly schedule against the radar's dates). Assumptions: `src/icp/data/strategy.toml`. Benchmark: `icp bench
strategy` reads the other six reports. Tests: `tests/test_strategy.py`.
