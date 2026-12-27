# PRD: Pre-trade compliance and restricted lists

| | |
| --- | --- |
| Product | Pre-trade compliance engine, restricted/watch/grey lists, rule management |
| Owner | Product manager, compliance technology |
| Stakeholders | Chief Compliance Officer; compliance advisory and monitoring; trading desk heads; OMS engineering; operations; internal audit |
| Status | Reference implementation complete on synthetic data; this PRD describes the production product it stands for |

## 1. Summary

Replace the current pre-trade engine with one that checks every order against the rules in force for its fund that
day, sees through derivatives and depositary receipts to the issuer, counts today's open orders, explains its
decisions to the right audience, and can be switched on desk by desk with evidence that it behaves as intended.

## 2. Problem

The current engine was built for a single-fund equity book. Four problems follow:

1. **It only sees equities.** A restricted issuer can be traded through its ADR, options, convertible or CDS. The
   control test in this repository finds that probes in every non-equity instrument of a restricted issuer pass the
   legacy engine, and four such orders filled in the history.
2. **Rules live in code and people's heads.** Limits are hard-coded, have no citations, and nobody can say which rule
   was in force on a given day. One rule is applied before its effective date and nobody knew until shadow mode.
3. **It checks yesterday's positions only.** Two orders in the same name on the same day can together breach a
   limit that each passes alone.
4. **It cannot be changed safely.** There is no way to see what a rule change would do before it goes live, and no
   way to compare a new engine with the old one before cutover. So nothing changes.

Consequences: trading in restricted names (regulatory and reputational exposure), concentration and ownership
breaches found after the fact, and a compliance team that spends its time on manual pre-clearance and
reconciliations instead of judgement.

## 3. Users and jobs

Full personas: [docs/product/personas.md](../../docs/product/personas.md).

| User | Job to be done |
| --- | --- |
| Trader / portfolio manager | Know immediately whether an order can go, and if not, what to do next, without learning things they must not know |
| Compliance analyst | Maintain lists and rules quickly and correctly; answer "why was this blocked?" in one place |
| Compliance officer | Approve changes, overrides and exceptions with the evidence in front of them; sign off cutover |
| OMS engineering | A fast, stable API with clear failure behaviour |
| Internal audit | Reconstruct any decision: the rule version, the list entry, the positions, the approver |

## 4. Goals and non-goals

**Goals**

- Every order checked against every applicable rule before it reaches the market, including through derivatives.
- Rules as data: versioned, cited, effective-dated, validated, reviewed.
- Decisions explained differently to the front office and to compliance; the grey list never disclosed.
- Cutover with evidence: shadow mode, explained disagreements, desk-by-desk gates, rollback.
- Changes previewed: backtests of rule changes; daily control tests of the lists.

**Non-goals (this release)**

- Post-trade compliance on end-of-day positions (a later phase reuses the same rules).
- Personal-account pre-clearance (roadmap project 6).
- Replacing the order management system or its own hard limits.

## 5. Requirements

Priority: P0 = launch blocker, P1 = needed before the last desk cuts over, P2 = later.

| # | Requirement | Priority | Acceptance criteria | In this repo |
| --- | --- | --- | --- | --- |
| R1 | Check an order against all rules in force for its fund on the trade date | P0 | Rules out of their effective dates are not applied; result names every rule hit | `engine.py`, `rules.py` |
| R2 | Look-through from ADRs, options, convertibles and CDS to the issuer | P0 | Restricted-list control test: zero gaps across all instrument types | `controls.py` |
| R3 | Limits on positions plus same-day open orders plus the order | P0 | A second same-day order that breaches is blocked | `engine._Context` |
| R4 | Exact arithmetic for limits | P0 | 10.004% against a 10% limit is a breach | `engine.exceeds` |
| R5 | Role-aware explanations; grey list never named to front office | P0 | Trader view shows "Held for compliance review" only; API test enforces it | `Decision.view` |
| R6 | Restricted, watch and grey lists with maker-checker; removal needs two approvals | P0 | Maker cannot approve; second approver required to lift | `lists.py` |
| R7 | Rules as versioned, cited, effective-dated data with schema validation | P0 | Invalid rule fails CI; every rule has a source | `rules.py`, `icp rules validate` |
| R8 | Overrides only for rules marked overridable, approved by a compliance officer | P0 | Hard limits cannot be overridden | `OverrideBook` |
| R9 | Shadow mode with attribution of every disagreement | P0 | Every disagreement classified; unexplained ones listed for investigation | `shadow.py` |
| R10 | Desk rollout gates computed from shadow results | P0 | A desk with unexplained disagreements cannot leave shadow | `rollout.py` |
| R11 | Locate check net of today's earlier short sales | P0 | A second short using the same locate is blocked | `_locate` |
| R12 | Disclosure-threshold warnings and legal-limit blocks from product 2 | P1 | India FPI 10% and futures limits block; reporting thresholds warn | `headroom.py` |
| R13 | Backtest of a proposed rule change, attached to the change request | P1 | Orders that would change, by fund and notional | `backtest.py` |
| R14 | Daily preventive and detective control tests of the restricted list | P1 | Report of probes, gaps and fills in restricted issuers | `controls.py` |
| R15 | AI-assisted drafting of rules from offering documents, evaluated by behaviour, approved by a person | P2 | Drafts never take effect without approval; evaluation catches known faults | `drafting.py` |
| R16 | Audit trail of every change and approval, tamper-evident | P0 | Hash chain verifies; edits detected | `core/audit.py` |

## 6. Non-functional requirements

| Area | Requirement |
| --- | --- |
| Latency | p99 under 25 ms per check at the OMS boundary in production; the reference implementation's timings are in the README |
| Availability | Fail closed for restricted and grey lists; fail open with logging for soft warnings; the choice per rule is explicit |
| Determinism | Same order, positions and rule version give the same result; replay reproduces live decisions exactly |
| Security | Deny-by-default entitlements; grey list readable by compliance officers and auditors only; SSO in front of the API |
| Auditability | Rule version, list version, inputs and outcome stored per decision; retention per records policy |
| Data | Positions, open orders, reference data and shares outstanding with freshness checks; stale data raises an exception, not a silent pass |

## 7. Success metrics

Details and definitions: [docs/product/metrics.md](../../docs/product/metrics.md).

| Metric | Target |
| --- | --- |
| Restricted-list control test gaps (all instrument types) | 0 every day |
| Unexplained shadow disagreements at cutover, per desk | 0 |
| Breaches of pre-trade rules found post-trade that the engine should have caught | 0 |
| Share of blocks overridden | Tracked; investigate a rule above 5% |
| Time from rule change request to production | Under 2 business days, with backtest attached |
| Trader-reported false blocks | Down quarter on quarter |
| p99 check latency at the OMS | Under 25 ms |

## 8. Build or buy

Vendor order-management and compliance suites cover standard concentration and list checks well. The reasons to
build the parts in this product are the firm-specific ones: look-through across every asset class the firm trades,
the firm's own aggregation across funds and entities, grey-list confidentiality, and the cutover evidence. The
recommended split is in [docs/product/roadmap.md](../../docs/product/roadmap.md): buy commodity checks where a vendor
is already in place, build the rules service, list service and shadow tooling, and keep rules as data so either can
evaluate them.

## 9. Rollout

[launch-plan.md](launch-plan.md): shadow for all desks, advisory, then enforcing desk by desk, with gates computed
from the shadow results and a tested rollback to the legacy engine.

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| New controls block legitimate trading on day one | Advisory stage first; overridable soft limits; desk-by-desk enablement |
| Look-through doubles alerts on derivatives desks | Review volumes in shadow; tune instrument mappings before advisory |
| Shares-outstanding data errors cause false ownership blocks | Reconciled two-vendor figure with corporate-actions calendar (product 2); data exceptions queue |
| Grey-list leakage through explanations or timing | Generic message; grey-list rule id hidden; same latency path for every order |
| Rule drafting by AI produces a wrong rule | Behavioural evaluation; maker-checker approval; drafts never auto-apply |
| Latency regressions | Budget in CI performance test; caching of reference data and exposures |

## 11. Dependencies

OMS integration for synchronous checks; position and open-order feeds; reference data with instrument-to-issuer
mappings; shares outstanding from two vendors; the firm's identity provider; product 2 headroom service.

## 12. Open questions

1. Which soft limits should fail open if a data feed is stale, and who decides per rule?
2. Should advisory-stage warnings be shown to traders for every desk, or only where the desk head agrees?
3. Who owns instrument-to-issuer mapping quality: reference data operations or compliance?
4. How long must decision inputs be retained to reconstruct a decision for a regulator?
