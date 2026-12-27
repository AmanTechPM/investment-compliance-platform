---
marp: true
title: Trade surveillance - alerts, cases and calibration
paginate: true
---

# Trade surveillance
## Alerts you can trust, and evidence that they work

30 minutes · surveillance analysts and supervisors

---

# Six detectors

| Detector | In one line |
| --- | --- |
| Spoofing | Orders on one side cancelled seconds after a smaller fill on the other |
| Wash trades | Buying and selling to yourself, repeatedly |
| Marking the close | A big share of closing volume, and the close moves your way |
| Front-running | An employee trades ahead of their desk's block order |
| Trading ahead | Trading a watch-list name before the news, in the news's direction |
| Unfair crosses | An internal cross away from the market price |

---

# What an alert gives you

- Where: account, instrument, day
- Score and the threshold it crossed
- Evidence: the events and features
- A summary, checked against the evidence

---

# Summaries state facts

- Every number is checked against the evidence.
- No conclusions: "is spoofing" or "should be reported" are not allowed.
- If a summary fails a check, you see the template instead.

You decide. Always read the evidence.

---

# Close or escalate

**Close**: you can state the innocent explanation. Write it for an auditor.

**Escalate**: you cannot explain it, or several alerts point the same way.

No bulk closes. Repeated closures for one reason are a calibration question.

---

# Four eyes on cases

- A supervisor closes a case.
- Not the person who opened it.
- Outcomes: no further action · referred to compliance · STOR drafted.

---

# How we know a detector works

- Planted cases: known abuse hidden in normal activity
- Sweeps: alerts and cases caught at each threshold
- Below the line: near-misses we review
- Outage experiments: what a missing feed would hide

<!-- Speaker: show the spoofing sweep in the product README; point to the two subtle cases just below the line. -->

---

# When data is missing

Every feed sends a control total. If what arrived does not match, it is an incident.

A lost cancel feed makes the spoofing detector blind. A market data gap at the close blinds marking-the-close.

---

# Questions

User guide: `products/03-trade-surveillance/user-guide.md`
