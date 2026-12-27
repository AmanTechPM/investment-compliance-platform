# User guide: disclosure and position-limit monitor

For regulatory reporting analysts and compliance officers. Examples use the synthetic firm.

## The daily routine

1. **Check data exceptions first.** Where the two shares-outstanding vendors disagree by more than 0.5%, the
   obligations that depend on which vendor is right are held for you rather than confirmed. Resolve them against the
   issuer's own filings or announcements.
2. **Review new obligations.** Each has a regime, a kind (notification, initial filing, amendment, limit breach), the
   holding, the deadline in the regulator's local time, and a cause.
3. **Prepare drafts** for filings due soon, and send them for approval.
4. **Escalate hard-limit breaches immediately**: India's foreign-investor limit and futures position limits are
   breaches to fix, not filings to make.

From the API: `GET /disclosure/obligations` (compliance roles only). In Python:

```python
from icp.scenario import build_scenario
from icp.disclosure.monitor import DisclosureMonitor

sc = build_scenario()
run = DisclosureMonitor(sc.ref, sc.history, sc.shares).run("dual")
for o in run.obligations:
    print(o.event_date, o.regime, o.kind, o.issuer_id, o.deadline, o.cause)
print(len(run.reviews), "obligations need a person to decide which vendor is right")
```

## Reading an obligation

| Field | Meaning |
| --- | --- |
| Event date | The day the holding crossed (for 13G, the month- or quarter-end it was measured at) |
| Deadline | When the filing must be made, in the regulator's local time and calendar |
| Cause | `trade` if trading caused the crossing; `corporate action` if a change in shares outstanding did; `trade and corporate action` if neither alone would have |
| Group | Who is aggregated: the whole firm, or an investor group for India |
| Public | For short selling, whether the notification is published individually |

### Deadlines worth knowing

- **13G** uses SEC business days, which skip federal holidays such as Columbus Day even though the exchanges are open.
  A 45-day deadline falling on a weekend moves to the next business day. Filings are accepted until 10 p.m. ET.
- **UK short selling** changed on 13 July 2026: notifications are due by 23:59 on the next business day, and the
  regulator publishes aggregated positions instead of individual ones. Before that date, 15:30 next day and
  individual publication from 0.5%.
- **EU short selling**: 15:30 on the next trading day; public from 0.5%.
- **India**: two working days for takeover-code disclosures; five trading days from settlement to cure a
  foreign-investor limit breach.

## Drill-down

Every holding can be broken down into the positions behind it and how each converts to shares: ADRs by their ratio,
options and convertibles if exercisable within 60 days (long measures) or by delta (net short measures). CDS never
count as shares.

```python
from datetime import date

DisclosureMonitor(sc.ref, sc.history, sc.shares).breakdown("UK02", "firm", date(2026, 7, 20), "net")
```

## Draft filings

A draft contains the fields the form needs, the shares-outstanding figure and its source, and the drill-down. You
prepare it; a compliance officer other than you approves it. The platform never submits anything: filing with the
regulator or exchange stays a manual step.

## Vendor disagreements

The monitor uses two vendors and an announced corporate-actions calendar. When a corporate action has taken effect
but a vendor still shows the old figure, the calendar corrects it until the vendor catches up. When the vendors still
disagree, an obligation that only one of them produces is held for review, with both figures shown.

Typical causes: a vendor's lag after a buyback or issuance, a units error (a figure ten times too big), or a
different share class definition. Record what you found; it feeds the vendor scorecard used in the build-or-buy
review.

## Pre-trade headroom

Traders see a warning before an order crosses a reporting threshold, and a block before it breaches a legal limit.
Warnings say which filing the order would create and when it would be due. A warning is not a prohibition: the
firm may intend to cross.
