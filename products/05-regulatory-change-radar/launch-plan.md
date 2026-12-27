# Launch plan: regulatory change radar

## Stages

| Stage | What happens | Exit gate |
| --- | --- | --- |
| 1. Profile and inventory | Entities, jurisdictions and activities agreed with legal; control inventory generated from the platform and owners confirmed | Inventory test passes; every control has an owner |
| 2. Backfill | Two years of items loaded from the current tracker and regulators' feeds; triage signed off item by item | Every row in the current tracker matched to a thread, or explained |
| 3. Parallel quarter | New items triaged in both the tracker and the radar | No disagreement on applicability left unexplained |
| 4. Requirement tests | A test for every open dated item, starting with the shortest runway | Every open item either has a failing test that names the gap, or has no control and an owner for building one |
| 5. Sign-off in the radar | The chief compliance officer signs off readiness from the register; the tracker is retired | One quarter of sign-offs from the radar |
| 6. Model-backed extraction | Run in shadow on new items; measured on the corpus; grounding failures reviewed | Agreement with analysts on the corpus and on a month of new items; no ungrounded date accepted |

## Order of work after launch

Open items are worked in order of runway, as the register lists them. As of 22 December 2026: the front-running
look-back (internal decision, 4 January 2027), the ownership limit (1 February 2027), Form SHO (2 January 2028) and
the UK transaction reporting changes (3 April 2028).

## Training

Analysts: triage, threading, writing the reason for a status. Control owners: what a requirement test is, and how
to make one pass. See the [training deck](training-deck.md) and the [user guide](user-guide.md).

## Rollback

The current tracker stays read-only until stage 5 ends. The radar's register can be exported to it at any time.
