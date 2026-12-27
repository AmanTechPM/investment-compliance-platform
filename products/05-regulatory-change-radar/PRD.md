# PRD: Regulatory change radar

| | |
| --- | --- |
| Product | Regulatory change management tied to the firm's controls, with readiness proven by tests |
| Owner | Product manager, compliance technology |
| Stakeholders | Chief compliance officer; regulatory change analysts; control owners (pre-trade, disclosure, surveillance, reporting, personal trading); legal; operations; technology risk |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

One register for every regulatory change that could affect the firm. Each item is screened against the firm's
regulated entities and activities, mapped to the controls that implement the affected requirement, and threaded
with earlier items on the same change. Each change has an owner and a date. Its status comes from evidence: a
change is ready when a requirement test passes against the platform's code, and open, with the reason stated, when
it fails or does not exist yet.

## 2. Problem

1. **Dates move and the tracker does not.** Form SHO was adopted with a January 2025 compliance date, and the SEC
   then extended it twice, to January 2026 and then January 2028. A tracker that recorded the first date shows a
   requirement that looks overdue. One that recorded the second shows a deadline that has passed.
2. **The same change arrives several times.** A policy statement, a press release, a law-firm alert and a trade
   press article each become separate rows, or one of them is missed because it was assumed to be a duplicate.
3. **Applicability is argued from memory.** Whether a rule applies depends on which entity does what where. That
   knowledge sits with a few people.
4. **"Ready" is self-attested.** The tracker shows a change as implemented because the control owner said so.
   Nobody checks whether the control behaves as the new rule requires on the date it takes effect.
5. **Internal policy changes are tracked separately.** A lower ownership limit or a longer holding period is a
   change to a control just like a new regulation, but it lives in committee minutes.

## 3. Users and jobs

| User | Job to be done |
| --- | --- |
| Regulatory change analyst | Triage every item in the inbox quickly and consistently; know what is open and what is due |
| Control owner | Know which changes touch my controls, by when, and what "done" means |
| Chief compliance officer | A single view of open changes and their runway; sign off that a change is implemented |
| Legal | Confirm applicability and interpretation for contested items |
| Operations, technology risk | Receive the changes routed to them (settlement, operational resilience) with dates |

## 4. Goals and non-goals

**Goals**

- No applicable change missed; every applicable change owned and dated.
- Dates from the latest official item in each thread; news never sets a date.
- Every applicable change mapped to the controls that implement it, or flagged as having none.
- Readiness proven by requirement tests run against the platform; a failing test names what is missing.
- Internal policy decisions handled the same way as regulation.
- A model-backed extractor allowed only behind grounding checks, measured on the corpus before use.

**Non-goals (this release)**

- Legal interpretation. The radar records the firm's reading of a change; legal owns it.
- A content feed. The radar triages what arrives; subscriptions to regulators' feeds and alerts stay as they are.
- Writing requirement tests automatically.

## 5. Requirements

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| C1 | Corpus of items with source, date, link, text and signed-off triage | P0 | Every real item links to the official source | `regulatory_items.toml` |
| C2 | Extraction of document type, effective and compliance dates, jurisdiction and topics | P0 | Matches the signed-off triage on the corpus | `ReferenceExtractor` |
| C3 | Firm profile: entities, jurisdictions, activities | P0 | Applicability matches the signed-off triage | `inventory.PROFILE` |
| C4 | Control inventory built from the platform | P0 | Every rule, regime and detector in the platform is in the inventory | `inventory.inventory` |
| C5 | Mapping from topics to controls | P0 | Precision and recall against the signed-off triage | `Radar.map_controls` |
| C6 | Threading; dates from the latest official item | P0 | Extensions replace dates; news never leads | `Radar.run`, `thread_status` |
| C7 | Requirement tests per change, run against the platform | P0 | Ready only with all tests passing | `REQUIREMENTS` |
| C8 | Statuses with reasons; owners from the controls' products or the route | P0 | Every row has an owner or is closed | `register` |
| C9 | Routing of topics outside compliance technology | P1 | Settlement and resilience items routed with dates | `ROUTES` |
| C10 | Closing an item through the platform's own change process | P1 | Rule change via maker-checker turns the item ready | `remediate_ownership_limit` |
| C11 | Model-backed extractor behind grounding | P2 | Ungrounded dates and values dropped; item sent to review | `LLMExtractor`, `ground` |
| C12 | Variants that switch parts off, to show what each part is for | P1 | Reported next to the reference | `VARIANTS`, `threading=False` |
| C13 | API with role-aware access | P1 | Front office cannot read the register | `GET /radar/register`, `radar.read` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Timeliness | Items triaged within two working days of publication |
| Traceability | Every status names its evidence: the test results or the reason it is open |
| Reproducibility | Triage as of a date can be re-run and gives the same register |
| AI governance | No model answer sets a date or a status on its own; see `docs/ai-governance.md` |
| Access | Register readable by compliance, surveillance and audit; sign-off by a compliance officer |

## 7. Success metrics

| Metric | Target |
| --- | --- |
| Applicable items found (recall), measured on the corpus and on audits | 100% |
| Applicable items with an owner and a date within two working days | 100% |
| Open items already past their date | 0 |
| Ready items with every requirement test passing | 100% (by construction) |
| Duplicate rows for one change | 0 |
| Model-backed extractor: items sent to review because of failed grounding | Reported per model; falling |

## 8. Build or buy

Regulatory intelligence vendors sell feeds, summaries and obligation libraries, and they are worth buying for
coverage. None of them knows the firm's controls or can run a test against them. Recommendation: buy the content
feed if coverage is a problem, and build the profile, the inventory, the threading and the requirement tests. Then
require the feed to deliver structured items (source, date, links) the radar can ingest.

## 9. Rollout

[launch-plan.md](launch-plan.md): backfill two years of items, run a quarter in parallel with the current tracker,
write requirement tests for every open dated item, then move sign-off into the radar.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| The profile is wrong or stale | Owned by the chief compliance officer's office; reviewed with each new entity or activity |
| Threading merges unrelated changes | Explicit references preferred over topic matching; every thread reviewed when it grows |
| Requirement tests encode a wrong reading of the rule | Legal reviews each test's description; tests cite the source item |
| Teams treat the radar as paperwork | Status comes from tests, so updating a row means changing the control |
| A model-backed extractor hallucinates a date | Grounding drops any date not in the text and sends the item to a person |

## 11. Open questions

1. Who owns Form SHO? No control covers it, and the compliance date is 2 January 2028.
2. Should internal policy decisions go through the radar before a committee approves them, so that the runway is
   known when the effective date is chosen?
3. Which items need legal sign-off on applicability, and which can the analyst close?
