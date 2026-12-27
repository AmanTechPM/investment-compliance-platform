# Decisions

Short records of the choices that shape the platform, in the order they were made.

## 1. Rules are data, with citations and effective dates

**Context.** The legacy engine's limits are in code; nobody can say which rule applied on a day or preview a change.

**Decision.** Rules live in `rulebook.toml`: a type (which picks an evaluator), parameters checked against the type's
schema, a severity, a citation, effective dates and a version. Loading fails on any invalid rule.

**Consequences.** Rule changes are reviewable diffs with backtests attached; adding a new kind of rule still needs
code (a new type). The AI drafter writes the same data, so it cannot invent behaviour the engine lacks.

## 2. Judge an order on its own effect

**Context.** A check that compares "yesterday's position" with "after this order" blames an order for the effect of
earlier orders the same day, and misses breaches built from several orders.

**Decision.** Every limit compares the position before the order (positions plus open orders) with the position
after it. An order that reduces an exposure is never blocked by the limit it moves away from.

**Consequences.** The engine needs the day's working orders. In shadow mode the replay supplies them exactly as the
live system saw them.

## 3. Exact arithmetic

**Context.** The legacy engine rounded percentages to two decimals before comparing, so 10.004% passed a 10% limit.

**Decision.** Ownership limits and disclosure thresholds compare integers and fractions; "more than 5%" and "5% or
more" are encoded as written.

## 4. The legacy engine is a configuration of the new one

**Context.** Shadow mode needs to explain each disagreement, not only count them.

**Decision.** `EngineSettings` switches off each behaviour the legacy engine lacks. Attribution re-runs a
disagreeing order with the legacy settings plus one documented difference at a time, then pairs, then all of them.
Anything still unexplained is a behaviour nobody wrote down.

**Consequences.** The simulation of the legacy engine must be faithful; replaying its recorded decisions with zero
mismatches is the test. In a real migration, the legacy engine itself would be replayed and the documented
differences would be features of the new one.

## 5. Two vendors and a person, not a "golden" number

**Context.** Any single shares-outstanding source is sometimes wrong; "take the lower of two" is conservative for
long thresholds but produces false short-position disclosures.

**Decision.** Correct both vendors with an announced corporate-actions calendar; confirm an obligation only when both
agree; route the rest to an analyst with both figures. For pre-trade headroom, where one figure is needed instantly,
use the lower of the two corrected figures.

## 6. Detectors produce candidates; calibration produces alerts

**Context.** Threshold sweeps, below-the-line review and tuning all need to see what lies just short of a threshold.

**Decision.** Each detector returns every candidate with its features and event ids; a calibration decides which
candidates alert.

**Consequences.** The harness runs a sweep without re-running detectors. Structural parameters (time windows) still
change the candidates themselves, which is why a front-running miss caused by the window does not appear below the
line.

## 7. Tuning works inside policy limits

**Context.** Left unconstrained, tuning against planted cases moved the trading-ahead threshold to just below the one
planted fund case: a perfect fit that says nothing about the next case.

**Decision.** Compliance sets bounds per threshold; tuning searches only inside them and reports what it gives up.

## 8. AI output is checked by code and approved by a person

**Context.** A drafted rule or an alert summary that is subtly wrong is worse than none.

**Decision.** Drafted rules are evaluated by behaviour on boundary probes and go live only through maker-checker
approval. Summaries are checked for unsupported numbers, missing key facts and conclusions; failures fall back to the
template. No feature needs a model; a model's results appear, under its own name, only once it has been run.
See [ai-governance.md](ai-governance.md).

## 9. README numbers come from reports

**Context.** Results typed by hand drift from the code.

**Decision.** `icp bench` writes `reports/*.json`; `icp report` renders every results table from them; CI fails if a
table, or a re-run of the benchmarks, disagrees with the committed reports.

## 10. Reporting controls are judged by what they find first

**Context.** Several controls fire on the same trade date for different reasons. Crediting every control that
touches an affected report would make the timeliness check look as if it found a wrong venue code.

**Decision.** Each planted defect lists the findings it can produce (control and reason). A control is credited only
for such a finding on a record the defect touched, and the earliest date wins. Existing and new controls are
reported side by side.

**Consequences.** Attribution is honest but depends on the signature list being right. A new defect needs its
signatures written before its result counts.

## 11. Every transaction reporting error gets a notification

**Context.** An early version drafted notifications only above a size threshold. The FCA expects an errors and
omissions notification for any error or omission a firm finds, including reports it never sent.

**Decision.** Every defect that touched a report gets a draft notification stating when it started and how many
reports it affected. A compliance officer decides and submits; the platform never sends.

## 12. A change is ready only when its requirement test passes

**Context.** Change trackers record "implemented" because a control owner said so. Nobody checks the control
against the new rule on the date it takes effect.

**Decision.** Each change has requirement tests that run the platform's own code on a probe. Status comes from the
tests: ready or assessed when all pass; open when one fails, none exists, or no control covers a topic. The
inventory the tests refer to is built from the platform, and a test checks that the two agree.

**Consequences.** Someone must write each test, and a wrong test encodes a wrong reading; legal reviews the test's
description. In return, updating the register means changing the control.

## 13. A thread's dates come from its latest official item

**Context.** Form SHO's compliance date moved twice. Taking any one item's date gives a deadline that is either
already past or wrong.

**Decision.** Items with the same jurisdiction and topics form a thread. Its dates come from the latest item that is
not news.

**Consequences.** Threading by topic can merge unrelated changes. Production would add explicit references.

## 14. Model answers are grounded before use

**Context.** A model asked for a compliance date may produce a plausible date that is not in the text.

**Decision.** A date from the model is kept only if it is written in the item. Document types, jurisdictions and
topics must come from the vocabulary. Anything dropped sends the item to a person.

## 15. Confidential refusals all read the same

**Context.** "Denied: the firm is trading this name" or "Denied: grey list" tells an employee something they must
not know.

**Decision.** Refusals because of the grey list, the watch list, a fund's order or trade, or the employee's desk carry
one generic message. Reasons the employee needs in order to plan (restricted list, prohibited instruments, holding
period) are named. Compliance always sees the real reasons.

**Consequences.** Employees may ask compliance more often; the probing monitor watches for repeated asking across
many names.

## 16. The pre-clearance policy is chosen on a replayed month

**Context.** Stricter policies prevent more and approve less. The choice is usually argued in the abstract.

**Decision.** Each candidate policy decides the same replayed month. The comparison shows the approval rate by desk
and which planted cases each policy prevents. The default, lists plus firm activity plus desk coverage, is the
least strict policy that prevents all four planted cases.

## 17. Build or buy: control standards first, assumptions second

**Context.** Scoring models for vendor decisions let a cheap option win while its control does not work, and mix
measured facts with guesses until nobody can tell them apart.

**Decision.** Each area has a control standard written in advance and checked on measured evidence. Only options
that meet it are scored. Assumptions (costs, coverage, agility, time, confidentiality, exit, weights) live in one
file, each option with a note on why, and never in the evidence. Every recommendation reports how often it wins when
the weights are redrawn, and how far its cost could grow before the runner-up wins.

**Consequences.** A close call is visible as one: surveillance is decided by a proof of concept on the harness, not
by the model. Candidate systems are stand-ins until a vendor runs on the same tests; the playbook says how.

## 18. The roadmap is checked against regulatory dates

**Context.** Staffing plans are argued from effort estimates, and regulatory dates are checked afterwards.

**Decision.** The backlog is scheduled week by week for several team sizes, with due dates taken from the change
radar. Work that could not meet its date with any team is reported separately: it needs a new date or an interim
control, not more people.

## 19. The API fails closed

**Context.** A compliance API that believes whoever says "compliance officer" would hand out the grey list.

**Decision.** Callers present signed, expiring tokens. Plain identity headers work only when the server listens on
its own machine. With no secret configured, the application does not start and `icp serve` refuses any other address.

**Consequences.** Trying the API locally stays one command. A real deployment replaces the shared secret with the
firm's identity provider behind the same `Identity` interface.

## 20. State is rebuilt from the audit chain

**Context.** Alert closures, cases and pre-clearance decisions were lost when the server restarted, and storing them
separately would create a second record that could disagree with the audit log.

**Decision.** The audit chain is the record. Each event holds what was decided and why, is flushed to disk before it is
accepted, and is replayed at start-up after the chain verifies. Decisions are restored as they were made, not made
again under today's policy.

**Consequences.** Start-up time grows with the log, and one process owns the file. Several servers would need a
database.
