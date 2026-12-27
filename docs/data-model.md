# Data model

## Reference data (`icp.firm.model`)

| Entity | Key fields | Notes |
| --- | --- | --- |
| `Issuer` | id (`US01`), name, country, market, sector, currency, domain | Names are invented; domains end in `.example` |
| `Instrument` | id (ISIN, `ZZ` prefix), symbol, asset class, issuer, shares per unit, delta, multiplier, option type, exercisable within 60 days, commodity, contract month, expiry | ADRs carry their ratio; options their multiplier and a synthetic delta; CDS map to the issuer but never to shares |
| `Fund` | id, legal entity, domicile, NAV, desks, flags (`ucits`, `fpi`, `iac_exempt`), investor group | Eight funds; two India funds form investor group `IG-1` |
| `Desk` | id, markets, traders | Six desks |
| `ListEntry` | id, list, issuer, added, removed, reason, funds, event date, event direction | Restricted, watch and grey; watch and grey entries carry the event that later became public |
| `CorporateAction` | id, issuer, kind, announced, effective, shares before and after | Buybacks and issuances; feed the calendar correction |
| `Order` | id, timestamp, trade date, fund, desk, trader, instrument, side, quantity, tag | `tag` names the synthetic scenario; engines never read it |

## Share equivalents (`icp.firm.measures`)

| Instrument | Long (beneficial ownership) | Net (short selling) |
| --- | --- | --- |
| Equity | quantity | quantity |
| ADR | quantity × ratio | quantity × ratio |
| Option, convertible | quantity × shares per unit, if exercisable within 60 days | quantity × shares per unit × delta |
| CDS | 0 | 0 |

## Pre-trade (`icp.pretrade`)

- `Rule`: id, name, type, severity, params, source, effective from/to, funds, overridable, owner, version.
- `Decision`: order id, outcome (pass < warn < review < block), results, rules evaluated, engine name. `view(principal)`
  returns what a role may see.
- `Disagreement` (shadow): order, live decision, new decision, explaining differences, category.

## Disclosure (`icp.disclosure`)

- `Point`: day, shares, denominator; `pct` is an exact fraction.
- `Obligation`: regime, kind, issuer, group, event date, deadline (time-zone aware), holding, detail, cause, public,
  hard limit. Its key (regime, kind, issuer, group, event date) is what scoring compares.
- `DraftFiling`: form, obligation, fields, breakdown, status, approval id.

## Surveillance (`icp.surveillance.data`)

| Record | Key fields |
| --- | --- |
| `OrderEvent` | id, timestamp, kind (new or cancel), order id, parent id, account, trader, desk, instrument, side, quantity, price, order type |
| `Execution` | id, timestamp, order id, parent id, account, trader, desk, instrument, side, quantity, price, liquidity, counterparty |
| `Bar` | instrument, minute, bid, ask, last, volume |
| `Employee` | id, desk, role, personal account |
| `PlantedCase` | id, pattern, strength (clear or subtle), account, instrument, day, event ids, description |

A detector `Candidate` carries the detector, account, instrument, day, score, features and the event ids behind it;
an `Alert` is a candidate that crossed the calibration. An alert catches a planted case when they share an event id.

## Reporting (`icp.reporting`)

| Record | Key fields | Notes |
| --- | --- | --- |
| `LeiRecord` | LEI, legal name, status periods (from, to, status), next renewal | LEIs are 20 characters with ISO 7064 MOD 97-10 check digits and the synthetic prefix `ZZZZ` |
| `InstrumentReference` | instrument id, venues (`UK`, `EU`), listed from | Stands in for the regulator's instrument reference data |
| `TxReport` | transaction reference, action (`NEWT`, `CANC`), executing entity, buyer, seller, capacity, instrument, quantity, price, currency, venue, trading time (UTC), short-selling indicator, decision maker, executor, source order id, trade date | `source` is the lineage back to the order |
| `Defect` | id, title, start, end, kind (accuracy, completeness, timeliness) | Planted in the as-run pipeline |
| `Detection` | control, day, reason, source order ids | What a control raised; attribution matches it to defects |
| `Remediation` | defect, cancellations, new reports, notification, what it covers | One per defect |
| 13F `Line` | issuer, title of class (`COM`, `ADR`), identifier, value (whole dollars), shares, `SH`, discretion | The ISIN stands in for the CUSIP |

## Change radar (`icp.radar`)

| Record | Key fields | Notes |
| --- | --- | --- |
| `Item` | id, source, published, title, link, synthetic, text, expected triage | Real items are summaries in our own words |
| `Extraction` | document type, effective date, compliance date, jurisdiction, topics, flags | Flags list what grounding dropped |
| `Control` | id (`rule:`, `regime:`, `report:`, `detector:`, `harness:`, `pa:`, `limits:`), title, product, covers (jurisdiction, topic) | Built from the platform |
| `Requirement` | thread, control, requirement in words, check | The check runs platform code and returns (passed, evidence) |
| `Thread` | id, items, status, reason, owner, date kind, governing date, controls, test results | One row of the register |

## Personal trading (`icp.pa`)

| Record | Key fields | Notes |
| --- | --- | --- |
| `Policy` | name, staged and working orders, executed look-back (trading days), desk coverage (days), universe ban, holding periods (effective-dated), look-forward days | Four candidate policies |
| `Request` | id, timestamp, employee, account, instrument, side, quantity | Instruments include personal-account-only ids (`SYN-ETF-1`, `SYN-STK-01`) |
| `Decision` | request, outcome (approved, exempt, pending review, denied), message, reasons, valid until | `view(principal)` shows reasons only with `pa.review` |
| `Activity` | working intervals and executions per issuer | The firm's own orders and trades |
| `Holdings` | lots per employee and instrument | From holdings reports and trades since |

## Identifiers

- ISINs: `ZZ` + ten digits + ISO 6166 check digit. `ZZ` is not an issued country code, so no synthetic identifier can
  collide with a real security.
- LEIs: `ZZZZ00` + a 12-character code + two ISO 7064 check digits. No issued LEI starts with `ZZZZ`.
- Orders `ORD-000001`, approvals `APR-00001`, alerts `AL-00001`, cases `CASE-0001`, drafts `DRF-0001`, transaction
  references `<order id>-<trade date>`, pre-clearance requests `REQ-0001` (replay) and `API-PA-00001` (API).
