---
marp: true
title: Personal-trading pre-clearance - ask first, answered at once
paginate: true
---

# Personal-trading pre-clearance
## Ask first. Get an answer at once.

10 minutes for everyone · 20 more for compliance

---

# Why

- Requests by e-mail took hours and answers varied
- Trading ahead of a fund's order is front-running, even by accident
- The new service sees what compliance sees, instantly

---

# How to ask

- From a **declared** account
- Instrument, buy or sell, quantity
- Before you trade, on the day you trade

---

# The answers

| You see | It means |
| --- | --- |
| Approved until 23:59 | Today only, up to the quantity asked |
| No pre-clearance needed | Exempt instrument |
| Restricted list | Do not trade the issuer, in any form |
| Code of ethics | Options, CDS, futures, convertibles, short sales |
| Holding period | 30 days; 60 days from 15 January 2027 |
| Not approved at this time | A reason we cannot share |

---

# "Not approved at this time"

- It is **not** an accusation
- It is the same message for several confidential reasons
- Telling you which one would reveal what the firm knows or is doing
- Asking about many names in a few days raises a case

---

# After you trade

- Your broker's feed is matched to your approval
- Trading later, more, or without asking is a break
- Quarterly report: within 30 days of the quarter-end
- Holdings report: at least once a year

---

# For compliance: what you see

- The same decision, with its reasons
- Which list entry, which fund, which desk, when
- Breaks, look-forward reviews, probing cases, attestation findings

---

# For compliance: the policy

| Policy | Trade-off |
| --- | --- |
| Lists only | Approves most; stops only list cases |
| + firm activity | Stops same-day front-running |
| + desk coverage (default) | Stops the day-before case too |
| No trading in the firm's universe | Stops nothing more; approves less |

The product README shows the measured rates.

---

# Questions

- User guide: `products/06-personal-trading/user-guide.md`
- Ask: `POST /pa/requests` · see your own: `GET /pa/requests/{id}`
