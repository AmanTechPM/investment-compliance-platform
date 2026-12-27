# 5. Regulatory change radar

Turns the regulatory inbox into a register of changes, each owned, dated and mapped to the firm's controls. A
change is marked ready only when a test that encodes its requirement passes against the code the platform runs,
never because someone ticked a box. Items about the same change are threaded: a consultation and its final rules, a
rule and each extension of its compliance date, a news story and the publication it reports. The dates always come
from the latest official word.

| Document | For |
| --- | --- |
| [PRD](PRD.md) | Problem, users, requirements, metrics, risks |
| [Launch plan](launch-plan.md) | Backfill, a quarter in parallel with the current tracker, then sign-off in the tool |
| [User guide](user-guide.md) | Regulatory change analysts, control owners and the chief compliance officer |
| [Training deck](training-deck.md) | A 30-minute session |

## How it works

```mermaid
flowchart LR
    inbox[Regulatory inbox] --> extract[Extract: type, dates, jurisdiction, topics]
    extract --> screen[Screen against the firm's profile]
    screen --> map[Map to controls in the inventory]
    map --> thread[Thread with earlier items]
    thread --> tests[Run requirement tests on the platform]
    tests --> register[Register: status, owner, date, evidence]
```

1. **Extract.** What kind of document it is, the dates it sets (when a change takes effect, and when firms must
   comply if that differs), where it applies and what it is about. The reference extractor reads cue phrases:
   "compliance is required from" and "exemption until" introduce a compliance date, "takes effect" and "applies from"
   an effective date, and "due by" and "follows on" are skipped. A model-backed extractor can fill the same fields.
   Its answers are grounded first: a date must be written in the item, and every value must come from the
   vocabulary.
2. **Screen.** The firm's profile lists each regulated entity and what it does: a US adviser that files Form 13F, a
   UK investment firm, an Irish UCITS, Indian foreign portfolio investors, and firm-wide policies. An item applies
   when one of its topics is something an entity in that jurisdiction does.
3. **Map.** The control inventory is built from the platform itself: every pre-trade rule, disclosure regime, report,
   detector, the surveillance harness and the personal-trading controls, each with the topics it covers. A test
   checks that the inventory and the platform agree.
4. **Thread.** Items with the same jurisdiction and topics form one thread. The thread's dates come from its latest
   official item, so an extension replaces the date it extends, and a news echo never sets a date.
5. **Test.** A requirement test turns a change into something the platform can fail. It runs the 13G regime on a
   holding that crosses 5% at a quarter-end and checks the deadline. It asks the personal-trading policy for its
   holding period on the day the new one starts. It checks whether a share traded only on EU venues is still
   reportable on 3 April 2028.

| Status | Meaning |
| --- | --- |
| ready | Every requirement test passes, for a change with a date |
| assessed | Every requirement test passes, for guidance with no date |
| open | A topic has no control, no requirement test has been written yet, or a test fails |
| routed | Every topic belongs outside compliance technology (settlement, technology risk) and has gone to its owner |
| not applicable | No entity of the firm does what the item covers |
| monitor | A speech or similar: no requirement |
| review | Nothing recognisable, or a model answer failed grounding: a person triages it |

## Results

<!-- BEGIN radar-pipelines -->
20 items (14 real publications summarised in our own words, 6 synthetic), triaged as of 2026-12-22 against 36 controls and 10 requirement tests.

| Pipeline | Document type | Effective date | Compliance date | Applies to the firm | Controls (precision / recall) | Threads (precision / recall) | Status | Register rows | Open items already past their date |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| reference | 20/20 | 20/20 | 20/20 | 20/20 | 1.00 / 1.00 | 1.00 / 1.00 | 20/20 | 16 | 0 |
| first date in the text taken as the effective date | 20/20 | 14/20 | 13/20 | 20/20 | 1.00 / 1.00 | 1.00 / 1.00 | 20/20 | 16 | 0 |
| topics read from the title only | 20/20 | 20/20 | 20/20 | 20/20 | 1.00 / 0.94 | 1.00 / 1.00 | 20/20 | 16 | 0 |
| no threading | 20/20 | 20/20 | 20/20 | 20/20 | 1.00 / 1.00 | 1.00 / 0.00 | 19/20 | 20 | 2 |
<!-- END radar-pipelines -->

Each row after the first switches one part off. Taking the first date in the text as the effective date loses
compliance dates and extensions. The register still has the right number of rows, but its dates mean the wrong
thing. Reading topics from the title alone misses controls. Without threading, superseded Form SHO compliance dates
show up as open items that look overdue, and the news echo of the UK short-selling rules becomes a second item with
no test behind it. The reference extractor was written against this corpus, so its row shows the pipeline works as
specified, not how it would score on next month's publications. The corpus is the yardstick a model-backed
extractor would be measured on.

### The register as of 22 December 2026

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

### Closing an item

<!-- BEGIN radar-remediation -->
Item S01 was open: firm-wide ownership limit in force on 1 Feb 2027: 14.9%. A compliance analyst proposed new rule FIRM-OWN-12.0 (12.0%) from 2027-02-01 and a compliance officer approved it (APR-00001: maker analyst-1, checker officer-1). The requirement test, run again on the changed rulebook, now reads "firm-wide ownership limit in force on 1 Feb 2027: 12.0%", and the item is ready.
<!-- END radar-remediation -->

The same route closes any open item that needs a rule change. The other open items need different work. S03 needs a
new trading-day look-back in the front-running detector, which is code. The PS26/15 scope change needs effective-dated
instrument scope in the reporting factory. Form SHO needs a control that does not exist yet.

## The corpus

Twenty items. The real ones are SEC, FCA, UK government and EU publications, summarised in our own words, with links:
the 2023 beneficial ownership amendments, Form SHO and both extensions of its compliance date, PS26/5 on UK short
selling, Market Watch 79 and 86, the 2022 Form 13F amendments, CP25/32 and PS26/15 on UK transaction reporting, T+1
in the US and UK, the Treasury clearing extension and DORA. The synthetic ones are the firm's own policy decisions
(a lower ownership limit, a longer holding period, a longer front-running look-back), a rule in a synthetic
jurisdiction "ZZ", a news echo and a conference speech. Each item carries the triage a reviewer signed off. File:
`src/icp/data/regulatory_items.toml`. Not legal advice.

## Simplifications

- Threading groups items with identical jurisdiction and topics. Two unrelated changes on the same topic would merge;
  production would also use explicit references (a policy statement names its consultation).
- Requirement tests are written by hand, one or two per change. The radar's job is to make them the only route to
  "ready", not to write them.
- The topic vocabulary is small and maps phrases to topics. A real feed needs a larger vocabulary and a review
  queue for items it cannot place.

## Code

`src/icp/radar/`: `corpus.py` (items and the signed-off triage), `extract.py` (reference extractor, variants,
model-backed extractor and grounding), `inventory.py` (profile, control inventory, requirement tests), `triage.py`
(screening, mapping, threading, statuses, register, evaluation, the S01 example). API: `GET /radar/register`. Tests:
`tests/test_radar.py`.
