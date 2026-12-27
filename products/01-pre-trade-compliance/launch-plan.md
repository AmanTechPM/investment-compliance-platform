# Launch plan: pre-trade compliance

The new engine replaces a live control, so the launch is about evidence and reversibility, not a date. Every stage
has an entry gate, an exit gate and a rollback.

## Stages

| Stage | What happens | Entry gate | Exit gate | Rollback |
| --- | --- | --- | --- | --- |
| 0. Build-out | Rules migrated to `rulebook.toml`, lists migrated, OMS integration in test | Rule inventory signed off by compliance | Every legacy rule mapped or retired, with citation | n/a |
| 1. Shadow (all desks) | New engine runs on every order; legacy decides; results logged | Replay of last quarter reproduces every legacy decision | Per desk: enough orders seen, zero unexplained disagreements | Switch off the shadow call |
| 2. Advisory (desk by desk) | Traders see the new engine's result next to the legacy decision | Desk gate passed; desk head agreed; trader training done | Two weeks without unresolved trader escalations; categories signed off by compliance | Hide the advisory panel |
| 3. Enforcing (desk by desk) | New engine decides; legacy runs in reverse shadow | Compliance officer sign-off; latency within budget; rollback rehearsed | 30 days of reverse shadow without an unexplained disagreement | Feature flag back to legacy for the desk, same day |
| 4. Decommission | Legacy engine switched off | All desks enforcing for 30 days | Legacy archived; replay tooling retained | n/a |

The gates in stages 1 to 3 are computed by `icp.pretrade.rollout.assess` from the shadow run. On the synthetic
history, every desk but credit passes; credit is held in shadow by three unexplained disagreements until the legacy
engine's effective-date behaviour is documented (see the README results).

## Order of desks

Start where the new controls matter most and disruption is lowest, finish where volume is highest:

1. **Macro** (low volume, new futures position-limit checks).
2. **India equity** (new foreign-investor limit blocks; small trader population).
3. **US equity** and **European equity** (look-through and grey list; most trader-facing change).
4. **Credit** (after the effective-date question is closed).
5. **Quant** last (highest volume, most latency-sensitive; advisory stage replaced by log review).

## Sign-offs

| Decision | Who | Evidence |
| --- | --- | --- |
| Rule inventory and citations | Head of compliance advisory | `icp rules validate`; mapping sheet |
| Category sign-off per desk | Compliance officer for the desk | Shadow disagreements by category, with examples |
| Enforcing per desk | Chief Compliance Officer delegate and desk head | Rollout gate output; latency report; rollback rehearsal |
| Decommission | Chief Compliance Officer; head of trading technology | 30 days of reverse shadow |

## Communications

| When | Audience | Message | Channel |
| --- | --- | --- | --- |
| T-4 weeks | Desk heads | What changes, which desks first, what advisory looks like | Meeting and one-page note |
| T-2 weeks | Traders per desk | 30-minute training ([training deck](training-deck.md)); user guide | Session, recording |
| Advisory start | Desk | What the advisory panel means; how to raise a false block | Chat channel, desk briefing |
| Enforcing start | Desk, operations, OMS support | Cutover time, support rota, rollback trigger | Email, runbook |
| Weekly | Compliance leadership | Gate status per desk, disagreements by category, overrides | Dashboard and note |

## Support

- A compliance analyst on call during market hours for the first two weeks of each desk's enforcing stage.
- False-block escalations go to the analyst with the order id; the decision view shows the rule, source and numbers.
- Severity 1 (a desk cannot trade): roll back that desk to legacy, then investigate.

## Rollback

Per-desk feature flag in the OMS integration, rehearsed before each enforcing stage. Rolling back does not lose
evidence: the new engine keeps running in shadow and the disagreement log continues.

## Launch metrics

Watch daily during each stage: disagreements by category, unexplained count, blocks and overrides per desk, trader
escalations, p99 latency, data exceptions (stale positions or reference data). Targets are in the
[PRD](PRD.md#7-success-metrics).
