---
marp: true
title: The disclosure monitor
paginate: true
---

# The disclosure monitor
## Every filing, every limit, on time

30 minutes · regulatory reporting, compliance officers

---

# What it replaces

- Spreadsheets fed by one shares-outstanding vendor
- Deadlines worked out by hand, per regime, per calendar
- Hard limits discovered after the trade

---

# One holding, many ways to count it

| Regime | Who is aggregated | What counts |
| --- | --- | --- |
| US 13D / 13G | Whole firm | Long shares, ADRs, options and convertibles exercisable within 60 days |
| EU / UK short selling | Whole firm | Net short, delta-adjusted |
| India takeover code, FPI limit | Investor group | Long |
| Futures position limits | Accounts the firm controls | Contracts; independent controllers only in the spot month |

---

# Calendars matter

- 13G: SEC business days. Columbus Day is a holiday for filings, not for trading.
- A 45-day deadline on a Saturday moves to Monday.
- UK short selling: from 13 July 2026, 23:59 T+1 and no individual publication.

<!-- Speaker: walk through the US05 storyline: quarter-end on 30 September, deadline 14 November is a Saturday, so
16 November. -->

---

# Why did this happen?

Every obligation says whether it came from a **trade**, a **corporate action**, or **both**.

A buyback can take the firm over 5% without a single trade.

---

# Two vendors are better than one, if a person decides

- Vendor A: a day late, and once a figure ten times too big.
- Vendor B: ten days late, and one issuer 3% too high.
- A corporate-actions calendar corrects stale figures.
- When they still disagree, you decide. The monitor never guesses.

<!-- Speaker: show the vendor table from the README. Point at "false obligations": a false public disclosure of a
short position is a real harm. -->

---

# Drafts, not submissions

1. The monitor drafts the filing with the holding breakdown.
2. You check it and send it for approval.
3. A different compliance officer approves.
4. You file it with the regulator. The platform never submits.

---

# Before the trade

- **Warn**: this order will create a filing, due on this date.
- **Block**: this order would breach a legal limit (India FPI 10%, futures position limits).

---

# Daily routine

1. Data exceptions
2. New obligations
3. Drafts due
4. Hard-limit breaches: escalate now

---

# Questions

User guide: `products/02-disclosure-monitor/user-guide.md`
