# Compliance technology strategy, 2027 to 2028

| | |
| --- | --- |
| To | Chief compliance officer; chief operating officer |
| From | Product manager, compliance technology |
| Date | 22 December 2026 |
| Asking for | Approval of the build-or-buy calls, the team for change work, a vendor proof of concept, and two interim measures |

The firm is synthetic and so is its data. The figures in the tables come from the platform's benchmarks and are
regenerated with `icp bench` and `icp report`. Costs are stated assumptions in engineer-years, not quotes. Not legal
advice.

## 1. Summary

Compliance technology fails in two ways: a control does not do what the policy says, or nobody can prove that it
does. We built six products on one firm, and each comes with the evidence that it works. This memo turns that
evidence into decisions for the next two years.

1. **Own the evidence everywhere; buy where the market is mature.** The firm should own shadow mode, the surveillance
   harness, the reporting reconciliation, the radar's requirement tests and the replayed months, whatever runs
   underneath. Data, regulatory content feeds, reporting engines and broker-feed aggregation are mature markets: buy
   them, and require every vendor to run on our evidence.
2. **Build where the firm is specific.** The pre-trade engine is the only option that meets its control standard.
   The pre-clearance decision service has to see the funds' orders without leaking them. The radar's mapping and
   tests only make sense against our own controls.
3. **Two close calls, decided on evidence, not on assumptions.** For surveillance, run the shortlisted packages on
   our harness for a month before choosing between buying and building. For disclosure data, the corporate-actions
   calendar does most of the work. A second vendor is insurance, and you should decide whether it is worth its
   licence.
4. **A small change team meets every regulatory date that can still be met** (section 6), provided the work starts
   in the order the radar sets.
5. **Two things cannot wait.** The front-running look-back cannot be in place by 4 January 2027 with any team, so
   we need an interim manual check from that date and a new effective date. Form SHO has no control and no owner.
   Its compliance date is 2 January 2028.

## 2. Where we stand

- **Pre-trade.** The legacy engine does not look through ADRs, options, convertibles or CDS to the issuer, so it
  lets restricted issuers trade through every instrument but their shares. Some of those orders filled last quarter.
  The new engine stops every probe, and shadow mode has explained its disagreements with the legacy engine desk by
  desk.
- **Disclosure.** Deadlines are right on each regime's calendar. Each vendor's shares-outstanding data, on its own,
  produces missed or false obligations, some of them public. With our corporate-actions calendar, one vendor's errors
  disappear entirely.
- **Surveillance.** Default thresholds produce more alerts than the team can review. Calibrated on the harness
  within capacity, the detectors catch every clear planted case, and every data outage is flagged.
- **Reporting.** The controls we had, our own validation and the regulator's gateway, found only the defects that
  broke a validation rule or the gateway's checks. Reconciliation and monitors found the rest within days.
- **Regulatory change.** Without threading, superseded Form SHO dates look overdue and the same change appears
  twice. With the radar, every open item has a reason, a date and an owner. Four are open.
- **Personal trading.** Pre-clearance against the lists alone stops one of the four planted front-running and
  trading-ahead cases. Seeing the funds' orders and the employee's desk stops all four, at a cost in approvals that
  the policy comparison makes explicit.

## 3. Principles

1. **Evidence is part of the product.** A control ships with the test that shows it works, and the test runs again
   whenever the control, the data or the regulation changes.
2. **Replay before switching, and before buying.** New engines run in shadow against the old. Candidate vendors run
   on the same probes, planted cases and replays as our own code.
3. **Build where the firm is specific; buy where the market is mature.** Look-through across our instruments,
   aggregation across our entities and confidentiality of our lists are ours to build. Data, content and
   submission engines are not.
4. **Every vendor runs on our evidence.** A vendor that cannot run on our harness, replay or corpus fails the
   control standard by default. It is a contract clause, not a courtesy.
5. **AI only where code can check it.** Models draft rules, summarise alerts and read publications. Code checks
   every output, and a person approves anything that acts.

## 4. Build or buy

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

- **Pre-trade: build.** Only the new engine meets the standard. Rules stay as data, so a vendor engine could
  evaluate them later if the market catches up on look-through.
- **Disclosure data: one vendor plus our calendar, for now.** With the calendar, that vendor's errors disappear. A
  second vendor helps only when the calendar itself misses an event. The reconciliation for two sources is already built,
  so a second vendor can be switched on if calendar misses start to appear.
- **Surveillance: decide after a proof of concept.** The model splits almost evenly between building on product 3
  and buying a package calibrated on our harness. The evidence for the package is a stand-in, so the decision
  should rest on the package's own results on our planted cases, sweeps, alert capacity and completeness checks. The
  [playbook](vendor-evaluation-playbook.md) sets out the test.
- **Reporting: buy the engine, keep our controls.** The vendor absorbs format changes such as PS26/15. Our
  reconciliation and monitors find what format checks cannot.
- **Regulatory change: buy a feed if coverage is a gap; triage it in the radar.** A feed alone cannot thread, map
  or test.
- **Personal trading: buy the platform for broker feeds and attestations; build the decision service.**

## 5. What it costs

<!-- BEGIN strategy-portfolio -->
| Portfolio | 5-year cost (engineer-years) | Control standards met | Choices |
| --- | --- | --- | --- |
| Cheapest option in each area | 51.0 | 1 of 6 | 1. build, 2. one vendor, 3. buy, defaults, 4. buy an engine, 5. feed + spreadsheet, 6. buy a platform |
| Recommended | 63.1 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. buy engine + our controls, 5. feed + our radar, 6. platform + our decision service |
| Build wherever a build option exists | 69.9 | 6 of 6 | 1. build, 2. one vendor + our calendar, 3. build, 4. build, 5. feed + our radar, 6. build |
<!-- END strategy-portfolio -->

Costs are five-year totals in engineer-years, with licences converted to the same unit. The cheapest choice in every
area fails most of the control standards. The gap between that and the recommended portfolio is what controls that
work cost. Building everywhere costs more again for no further standard met. The assumptions behind each figure are
in [strategy.toml](../../src/icp/data/strategy.toml). They are illustrative and should be replaced with quotes and
estimates before any budget is set. The [method](build-or-buy-method.md) shows how far each one can move before a
recommendation changes.

## 6. Team and roadmap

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

The order of work follows the radar. Dated work starts when its slack runs low, and the highest-value work fills the
time before: the pre-trade engine on the order management system path, then the reporting controls. Running the
products is a separate cost, included in the five-year figures above. The team in the table is for change work
only.

**Interim measures.** From 4 January 2027, surveillance checks employees' trades against their desk's block orders
of the previous trading day by hand, until the detector change is live. Form SHO needs an owner this quarter. Its
report is new work, and the date is fixed.

## 7. Operating model

- **Ownership.** One product owner per product, with a compliance subject-matter expert alongside. Second-line
  monitoring writes the planted cases the harness uses, so that the people who build the detectors do not also
  grade them.
- **Change.** Every rule, threshold, list and calibration change goes through maker-checker. A regulatory change is
  closed only when its requirement test passes.
- **Evidence in the release process.** The benchmarks run on every change. A failing control test or a changed
  result blocks the release until someone explains it.
- **Vendors.** Each contract carries the run-on-our-evidence clause, an exit plan and an annual re-evaluation on the
  same tests.
- **Review.** A monthly review with the chief compliance officer of the north-star metric (the share of controls
  with current, automated evidence that they work), the radar's open items, and each product's metrics.

## 8. Risks

| Risk | What we do about it |
| --- | --- |
| The assumptions are wrong | Replace them with quotes and estimates; each recommendation's break-even shows how much room there is |
| A vendor will not run on our evidence | It fails the control standard; we say so in the request for proposal |
| A small team depends on a few people | Pair on every product; runbooks; the benchmarks document behaviour |
| Regulatory dates move | Radar threads update the dates, and the roadmap is rerun |
| We build too much | Build only where the standard cannot be met otherwise or the firm is specific; revisit yearly |
| Evidence from synthetic data flatters the controls | Planted cases written by second line; production replays before each switch |

## 9. Decisions requested

1. Approve the calls for pre-trade (build), reporting (buy the engine, keep our controls), regulatory change (feed
   and radar) and personal trading (platform and our decision service).
2. Approve a one-month proof of concept for up to two surveillance packages on our harness, with the decision to
   follow.
3. Decide whether a second shares-outstanding vendor is worth its licence as insurance.
4. Approve the change team in section 6.
5. Approve the interim manual front-running check from 4 January 2027 and a new effective date for the detector
   change, and name an owner for Form SHO.
