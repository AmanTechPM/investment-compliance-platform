---
marp: true
title: Pre-trade compliance - what changes for you
paginate: true
---

# Pre-trade compliance
## What changes, and why

30 minutes · traders, portfolio managers, desk assistants

<!-- Speaker: introduce yourself and the compliance analyst on call. Say up front: the goal is fewer surprises, not
more blocks. -->

---

# Why we are replacing the engine

- The old engine only saw **shares**. A restricted issuer could be traded through its ADR, options, convertible or CDS.
- It checked **yesterday's positions only**. Two orders on the same day could together breach a limit.
- Its rules lived in code. Nobody could show which rule applied on a given day, or preview a change.

<!-- Speaker: the control test found that every non-equity probe in a restricted issuer passed the old engine. Do not
name issuers from the real lists. -->

---

# Four results

| Result | What you do |
| --- | --- |
| **Pass** | Nothing |
| **Warn** | Go ahead if intended; compliance is informed |
| **Review** | Wait. Do not resubmit or split the order |
| **Block** | Change the order, or request an override if allowed |

---

# Restrictions follow the issuer

If an issuer is restricted, every instrument is restricted:

shares · ADRs · options · convertibles · CDS

<!-- Speaker: ask the room for an instrument we trade that maps to an issuer and is not on the list. If someone names
one, note it for reference data. -->

---

# Limits count today's orders

Limit check = last night's position **+ today's working orders + this order**

A second order in the same name can be blocked even when the first passed.

---

# "Held for compliance review"

- No reason is given, on purpose.
- Do not ask colleagues or guess why.
- A compliance officer will contact you.

<!-- Speaker: this is the grey list. Never say the words "grey list" to traders in the session beyond what the slide
says: the confidentiality is the point. -->

---

# Overrides

- Some limits can be overridden by a compliance officer, for one order, with a reason.
- Hard limits cannot: the restricted list, legal holding limits, futures position limits.
- Write the reason for an auditor reading it in two years.

---

# How we switch over

1. **Shadow**: the new engine runs silently next to the old one.
2. **Advisory**: you see the new result next to the old decision. The old engine still decides.
3. **Enforcing**: the new engine decides. We can switch your desk back the same day if needed.

Your desk moves only when every difference between the two engines is explained.

---

# If something looks wrong

- Message the compliance analyst on call with the **order id**.
- We can see the rule, its version, the list entry and the positions behind every decision.
- Severity 1 (you cannot trade): we roll your desk back first and investigate after.

---

# Questions

User guide: `products/01-pre-trade-compliance/user-guide.md`

Compliance analyst on call: see the desk channel
