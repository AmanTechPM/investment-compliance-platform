# Roadmap

## Now: the six products in this repository

| Product | Status | Next |
| --- | --- | --- |
| 1. Pre-trade compliance and restricted lists | Reference implementation, shadow evidence, rollout gates | OMS integration; post-trade checks on the same rules |
| 2. Ownership, short-position and position-limit monitor | Reference implementation, vendor evaluation | Legal review of each regime; vendor regime content evaluation |
| 3. Trade surveillance with a harness | Reference implementation, harness, checked summaries | Trading-day look-back for front-running (radar item S03); planted cases written by second line |
| 4. Regulatory reporting factory | Reference implementation, replayed quarter, 13F controls | The new UK transaction reporting scope and fields for 3 April 2028 (radar item R10); EMIR and fund reporting on the same pattern |
| 5. Regulatory change radar | Reference implementation, corpus, requirement tests | An owner and a control for Form SHO (2 January 2028); a model-backed extractor measured on the corpus |
| 6. Personal-trading pre-clearance | Reference implementation, replayed month, policy comparison | Declared-accounts register and broker feeds for all staff; shadow month |

## Strategy

Project 7 ([products/07-strategy](../../products/07-strategy/)) turns the products' evidence into build-or-buy
calls and checks the team size against the radar's dates. Its recommendations replace the qualitative table below
wherever the two differ. Two calls are left open on purpose: surveillance waits for a proof of concept on the
harness, and a second shares-outstanding vendor is a question of insurance.

## Next

| Item | Why |
| --- | --- |
| Replace the strategy's illustrative assumptions with quotes and estimates | The model is only as good as its inputs; the break-evens show which inputs matter |
| Surveillance proof of concept on the harness | The model splits almost evenly; the package's own evidence decides |
| Interim front-running check from 4 January 2027 | The detector change cannot be ready by then with any team |
| An owner and a control for Form SHO | Compliance on 2 January 2028; no control exists |

## Build or buy

| Capability | Recommendation | Why |
| --- | --- | --- |
| Standard pre-trade checks (concentration, lists) | Buy or keep the OMS vendor's where it exists | Commodity; vendor maintains it |
| Look-through, firm aggregation, grey-list handling | Build | Firm-specific; where the legacy engine failed |
| Rules as data, shadow mode, rollout gates, backtests | Build | Evidence and change safety are the differentiator |
| Disclosure regime content | Buy if a vendor covers the firm's regimes | Legal maintenance is the expensive part |
| Aggregation, two-vendor reconciliation, headroom to pre-trade | Build | Depends on the firm's entities and data |
| Surveillance detection and case management | Buy if licensed | Mature market |
| Surveillance harness, completeness checks, summary checks | Build, and require vendors to run on it | Independence of evidence from the detection vendor |
| Reporting engine and submission | Keep or buy | Mature market; format checks are commodity |
| Reconciliation, lineage, attribution, remediation | Build | Needs the firm's golden sources; this is what finds errors |
| Regulatory content feed | Buy if coverage is a gap | Breadth of sources |
| Profile, control inventory, threading, requirement tests | Build | Only the firm knows its controls |
| Broker-feed aggregation, attestation workflow | Buy if licensed | Mature market |
| Pre-clearance decision service | Build | Must see staged orders and the grey list without leaking either |

The scoring used in evaluations is implemented in project 7: a control standard on measured evidence first (can
it run on our harness, our storylines and our shadow replay, and does it pass), then coverage, change safety
(agility), time to value, data handling (confidentiality), total cost over five years including internal run cost,
and exit cost.

## Risks to the roadmap

- Data quality (instrument-to-issuer mapping, shares outstanding, PA broker feeds) limits every product; data
  ownership must be agreed before scale-up.
- Regulatory change (Form SHO in 2028; the new UK transaction reporting rules in 2028) needs a standing process,
  which product 5 now provides; its open items are the next work for products 3 and 4.
- Compliance team capacity to review evidence: the products save time only if reviews use the generated evidence
  rather than re-creating it.
