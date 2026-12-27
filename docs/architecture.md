# Architecture

One Python package, `icp`, with a core shared by six products and a synthetic firm they all run on.

## Layers

| Layer | Modules | Responsibility |
| --- | --- | --- |
| Core | `core/calendars`, `entitlements`, `approvals`, `audit`, `ids` | Business-day calendars per regulator and market; deny-by-default roles; maker-checker approvals; hash-chained audit log; ISIN check digits |
| Synthetic firm | `firm/model`, `reference`, `market`, `measures`, `history`, `scenario` | Issuers, instruments, funds, desks; prices and corporate actions; two shares-outstanding vendors; four months of orders decided by the legacy engine |
| Product 1 | `pretrade/*` | Rules, lists, engine, shadow mode, rollout gates, backtests, control tests, rule drafting |
| Product 2 | `disclosure/*` | Regimes, monitor, position limits, headroom for pre-trade, draft filings |
| Product 3 | `surveillance/*` | Intraday month, detectors, harness, cases, summaries |
| Product 4 | `reporting/*` | LEIs and instrument scope, transaction reports (expected and as run), the quarter's controls and attribution, remediation, Form 13F |
| Product 5 | `radar/*` | Corpus, extraction and grounding, firm profile, control inventory, requirement tests, triage and register |
| Product 6 | `pa/*` | Pre-clearance policy and decisions, the replayed month, post-trade review, attestations, probing monitor |
| Strategy | `strategy/*` | Evidence per build-or-buy option, the scoring model with standards and robustness, the roadmap against the radar's dates |
| AI | `ai/client` | OpenAI-compatible client; used only when configured |
| Delivery | `api/app`, `cli`, `experiments`, `report` | HTTP API with role-aware views; command line; benchmarks; README generation |

## How the products connect

- **Pre-trade asks disclosure for headroom.** The engine calls a `HeadroomProvider` (a protocol defined in
  `pretrade/engine.py`, implemented by `disclosure/headroom.py`) with the order's effect on positions. Disclosure
  answers with warnings (a filing would become due) or blocks (a legal holding limit would be breached). Pre-trade
  does not know any disclosure regime, and disclosure does not know how orders are checked.
- **Surveillance reads the watch list from pre-trade's list service** and the start-of-day positions from the same
  history, so a marking-the-close alert can show the position that gave the incentive.
- **Reporting derives its reports from the same history.** Every filled order in UK and EU shares is a reportable
  execution. The fund master supplies the LEIs, and the Form 13F comes from the same positions the disclosure
  monitor aggregates.
- **The change radar tests the other products.** Its control inventory is built from the rulebook, the disclosure
  regimes, the reports, the detectors and the personal-trading policy. Each requirement test runs one of them on a
  probe: the 13G regime on a quarter-end crossing, the policy's holding period on a date. An item that needs a rule
  change is closed through product 1's maker-checker rule-change queue.
- **Personal trading reads the surveillance month.** Employees, their broker feeds and the funds' intraday orders
  come from product 3's month, and the lists come from product 1's list service. Product 3's front-running and
  trading-ahead cases become the cases pre-clearance should prevent.
- **The strategy reads every product's evidence.** `icp bench strategy` runs last and takes the other six reports
  as its measured inputs; it runs one candidate configuration itself (the pre-trade module on the restricted-list
  probes). Its roadmap takes due dates from the radar's register.
- **All six share entitlements, approvals and the audit log.** A list change, a rule change, an override, a filing
  draft, a calibration change, a case closure and a pre-clearance request all go through the same entitlements, and
  the changes go through the same maker-checker queue and audit chain.

## The synthetic firm

`build_scenario(seed=7)` builds everything deterministically:

1. Reference data: 100 issuers across the US, UK, EU and India; equities plus ADRs, options, convertibles and CDS for
   some issuers; a synthetic wheat future with three contract months. ISINs use the `ZZ` prefix with valid check
   digits; issuer domains end in `.example`.
2. Market data: daily closes (with moves on watch- and grey-list event dates), four corporate actions, and two
   shares-outstanding vendors with known lags and errors.
3. Storylines: fourteen positions that cross disclosure thresholds on dates chosen to exercise each rule.
4. Planted orders: six patterns the new pre-trade engine must treat differently from the legacy one.
5. History: background orders for every fund plus storylines and planted orders, each decided by the legacy engine
   as the live system; rejected orders never trade.

`simulate_month` builds a separate intraday month (September 2026) for surveillance from the same reference data
and daily closes. Personal trading adds to that month: requests for each employee trade, trades in companies outside
the firm's universe, and planted breaches of the code of ethics.

## Design choices

The main decisions and their trade-offs are in [decisions.md](decisions.md). In short: rules are data; the engine
judges an order on its own effect; arithmetic is exact; the legacy engine is simulated as settings of the new one so
differences can be switched on one at a time; detectors are split into candidates and calibration; reporting
controls are judged by what they find first; a change is ready only when its requirement test passes; pre-clearance
refusals for confidential reasons all read the same; AI output is always checked by code and approved by a person.

## What production would add

| Here | Production |
| --- | --- |
| Audit chain in a file, API state rebuilt from it, one process | Database with row-level history; audit events to write-once storage; several servers |
| Signed tokens from a shared secret | Tokens from the firm's identity provider; TLS at a gateway; service-to-service authentication |
| Synthetic feeds | OMS drop copy, market data, vendor feeds, broker PA statements, with control totals |
| Batch runs | Event-driven pre-trade service on the OMS path; scheduled disclosure and surveillance runs |
| Replayed reporting quarter | Daily reconciliation against stored golden-source extracts; submission through the existing channel |
| A corpus file of publications | Regulators' feeds and a content vendor, triaged in the radar; requirement tests run in CI on every change |
| Synthetic broker feeds and requests | Broker-feed aggregation, a declared-accounts register, and pre-clearance on the employee portal |
| Reports in `reports/` | Metrics store and dashboards; harness results stored with each calibration version |
