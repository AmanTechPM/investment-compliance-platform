# User guide: regulatory change radar

For regulatory change analysts, control owners and the chief compliance officer.

## Reading the register

`GET /radar/register` returns one row per thread, soonest date first. Filter with `?status=open`:

```bash
curl 'localhost:8000/radar/register?status=open' -H 'X-User: ana' -H 'X-Role: compliance_analyst'
```

| Field | Meaning |
| --- | --- |
| thread, items | The thread's id (its first item) and every item in it |
| title, url | The latest official item: the one the dates come from |
| status, reason | See the table below; the reason says what is missing or what passed |
| owner | The products whose controls are affected; "unassigned" when no control exists; the function an item was routed to |
| date_kind, date, days_remaining | "compliance" or "effective", the date, and the runway as of the triage date |
| controls | Controls mapped from the thread's topics |
| tests | Each requirement test: the control, the requirement in words, passed or not, and the evidence |

| Status | What to do |
| --- | --- |
| open, no control | Find an owner and decide whether to build a control or buy one |
| open, no requirement test | Write the test (below) |
| open, a test fails | The control owner changes the control; the test passes when the change is live |
| ready, assessed | Nothing, unless a new item joins the thread |
| routed | Confirm the receiving function has it and knows the date |
| review | Triage by hand: the item could not be placed, or a model answer failed grounding |

## Adding an item (analysts)

Add an entry to `src/icp/data/regulatory_items.toml` with the source, publication date, title, link, a summary in
your own words, and the triage you sign off:

```toml
[[item]]
id = "S07"
source = "ZZ regulator (synthetic)"
published = 2026-12-18
title = "Synthetic jurisdiction ZZ shortens its settlement cycle"
url = "https://regulator.example/zz/settlement"
synthetic = true
text = "A regulator in the synthetic jurisdiction ZZ will shorten its settlement cycle to one day. The change applies from 1 June 2027."
expected = { doc_type = "final rule", effective = 2027-06-01, applicable = "not applicable", controls = [], status = "not applicable" }
```

Summarise in your own words. Never paste the publication. Write dates in the form "1 June 2027" next to a phrase that
says what they are ("applies from", "compliance is required from", "must implement by").

## Writing a requirement test (control owners)

A requirement test is a small function that exercises your control and returns whether it meets the change, with
evidence in words. Add it to `REQUIREMENTS` in `src/icp/radar/inventory.py`, keyed by the thread's id and your
control's id. Good tests run the real code on a probe. Examples from the platform:

- Run the UK short-selling regime on a 0.6% net short on 10 and 13 July 2026, and check the deadline and the public
  disclosure each day.
- Ask the personal-trading policy for its holding period on 14 and 15 January 2027.
- Look up the binding firm-wide ownership limit in force on 1 February 2027.

If the control cannot express the change at all, say so in the evidence. The front-running detector's look-back is
in minutes, and "the previous trading day" needs a new parameter: that is a code change, not a new threshold.

## Closing an item that needs a rule change

Propose the rule through the usual maker-checker route. When it is approved, the radar runs the requirement test on
the changed rulebook. Item S01 is the worked example in the product README: a new 12% firm-wide ownership rule from 1
February 2027, proposed by an analyst and approved by a compliance officer, turns the item from open to ready.

## Who can do what

| Action | Roles |
| --- | --- |
| Read the register | Compliance, surveillance, auditors (`radar.read`) |
| Triage items | Compliance analysts and officers (`radar.triage`) |
| Sign off readiness | Compliance officers (`radar.signoff`) |
