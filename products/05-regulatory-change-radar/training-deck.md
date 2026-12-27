---
marp: true
title: Regulatory change radar - ready means a test passes
paginate: true
---

# Regulatory change radar
## Every change owned, dated, mapped, and tested

30 minutes · regulatory change analysts and control owners

---

# Why

- Form SHO: adopted for January 2025, extended to January 2026, then to January 2028
- A tracker that kept the first date shows a requirement that looks overdue
- The same change arrives as a policy statement, a press release and three articles
- "Implemented" today means the control owner said so

---

# The pipeline

1. **Extract**: type, dates, jurisdiction, topics
2. **Screen**: does an entity of ours do this, there?
3. **Map**: which controls cover these topics?
4. **Thread**: same change as an earlier item?
5. **Test**: does the control do what the change requires, on the date?

---

# Two kinds of date

| Phrase | Date |
| --- | --- |
| "takes effect on", "applies from", "effective" | Effective |
| "compliance is required from", "exemption until", "implement by" | Compliance |
| "due by", "follows on" | Neither: a filing date or a later phase |

---

# Threads

- Same jurisdiction, same topics → same thread
- Dates come from the **latest official item**
- An extension replaces the date it extends
- News never sets a date

---

# Statuses

| Status | Means |
| --- | --- |
| ready / assessed | Every requirement test passes |
| open | No control, no test yet, or a test fails |
| routed | Settlement, technology risk: sent to the owner |
| not applicable · monitor · review | Closed, a speech, or needs a person |

---

# A requirement test

```python
def _holding_period(p):
    before = p.pa_policy.holding_period(date(2027, 1, 14))
    after = p.pa_policy.holding_period(date(2027, 1, 15))
    return after >= 60, f"holding period {before} days ... {after} days from 15 Jan 2027"
```

Runs the real policy. Passes only when the change is live.

---

# Closing an item

- Ownership limit to 12% from 1 February 2027: **open**
- Analyst proposes the rule; officer approves (four eyes)
- The test runs again on the new rulebook: **ready**

---

# When a model helps

- A model can fill the same fields
- A date it gives must be written in the item, or it is dropped
- Anything dropped sends the item to a person
- No model answer sets a date or a status on its own

---

# Questions

- User guide: `products/05-regulatory-change-radar/user-guide.md`
- Register: `GET /radar/register?status=open`
