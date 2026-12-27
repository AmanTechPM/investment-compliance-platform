---
marp: true
title: Regulatory reporting factory - finding our own errors first
paginate: true
---

# Regulatory reporting factory
## Finding our own errors before the regulator does

30 minutes · regulatory reporting analysts and compliance officers

---

# Why

- Our validation and the regulator's gateway check **format**
- Neither notices a report we never sent, a valid but wrong field, or a batch sent twice
- Errors found by a regulator's query or an audit mean months of back-reporting
- We replayed last quarter to see what we would have caught

---

# Expected vs as run

| Expected | As run |
| --- | --- |
| The rules applied to the golden sources | What production actually sent |
| Fund master and LEIs | Including a wrong LEI after a master-data change |
| Regulator's instrument reference data | Including a scope table missing three issuers |
| UK calendar | Including a scheduler on the US calendar |

The difference between the two is what our controls should find.

---

# Seven controls

| | Control | Runs |
| --- | --- | --- |
| C1 | Our validation (today) | Before sending |
| C2 | Regulator's gateway (today) | On receipt |
| C3 | Completeness reconciliation | T+2, 07:00 |
| C4 | Accuracy reconciliation | T+2, 07:00 |
| C5 | Distribution monitors | Each batch |
| C6 | Timeliness, UK calendar | Daily |
| C7 | LEI renewal watch | Daily, 30 days ahead |

---

# What last quarter showed

- Our two controls found only the defects that broke a format rule or the gateway
- Reconciliation and monitors found the rest within days, not months
- The LEI watch raised the renewal before the LEI lapsed

See the generated table in the product README.

---

# The morning routine

1. Late reports (C6)
2. Missing and duplicate reports (C3)
3. Wrong fields (C4)
4. Monitor alerts (C5)
5. LEIs due for renewal (C7)

Group by root cause, then count.

---

# Fixing it

| Defect | Fix |
| --- | --- |
| Wrong field | Cancel and resubmit |
| Duplicate | Cancel |
| Missing | Submit |
| Late, now correct | Nothing to resubmit |

**Every one** gets an errors and omissions notification: when it started, how many reports.

---

# Notifications

- The factory drafts; a compliance officer decides and submits
- The draft says "DRAFT - not sent"
- One notification per root cause, not per report

---

# Form 13F in four checks

1. Filing test: $100m at any month-end
2. Lines from the book: longs only, all funds, nearest dollar
3. K1 schema · K2 reconciliation · K3 price
4. Due 45 days after the quarter-end

A clean K1 is not a correct filing.

---

# Questions

- User guide: `products/04-regulatory-reporting/user-guide.md`
- Findings: `GET /reporting/defects`
- Drafts: `GET /reporting/notifications/{defect}`
