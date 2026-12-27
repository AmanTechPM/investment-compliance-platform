# User guide: regulatory reporting factory

For regulatory reporting analysts and compliance officers. Examples use the synthetic quarter (July to October
2026) and the synthetic reporting entity, Example Capital (UK) LLP.

## The morning routine (analysts)

1. **Timeliness (C6).** Anything accepted after 23:59 on the UK working day after the trade? Each late report is
   listed with the deadline it missed. A run of late reports around holidays usually means a calendar problem.
2. **Completeness (C3).** For each trade date two working days back: executions with no accepted report, and
   executions with more than one.
3. **Accuracy (C4).** For the same trade dates: accepted reports whose fields differ from the golden sources, by
   field.
4. **Monitors (C5).** Yesterday's batch against the order system: more reports than executions, short sales in the
   order system with none flagged in the reports, a jump in the off-venue share, times outside venue hours.
5. **LEI watch (C7).** Any LEI the firm reports with, its own or a fund's, due for renewal within 30 days.

`GET /reporting/defects` returns the quarter's findings with the control that found each defect first:

```bash
curl localhost:8000/reporting/defects -H 'X-User: ana' -H 'X-Role: compliance_analyst'
```

## Working a finding

| Finding | Usual cause | What to do |
| --- | --- | --- |
| Missing reports (C3) | Scope table, instrument reference data, a failed batch | Fix the cause; submit the missing reports; notification |
| Duplicates (C3, C5 volume) | A batch re-run under new references | Cancel the duplicates; notification |
| Field mismatch (C4) | A mapping or master-data change | Fix the mapping; cancel and resubmit the affected reports; notification |
| Short sales not flagged (C5) | A side mapping that drops the short indicator | Same as a field mismatch; check the order system's side codes |
| Off-venue share jumped (C5) | Venue table change | Same as a field mismatch |
| Times outside venue hours (C5) | Local time written as UTC | Same as a field mismatch |
| Late (C6) | Scheduler calendar, gateway rejections, held reports | Fix the cause; reports already corrected need no resubmission but still need a notification |
| LEI due for renewal (C7) | Renewal not started | Raise with the entity's LEI owner the same day |

Group findings by cause before you count them, and record the date the cause started. The notification needs both
dates.

## Notifications (compliance officers)

For any error or omission found in transaction reports, including reports never sent, the FCA expects an errors and
omissions notification. The factory drafts one per root cause:

```bash
curl 'localhost:8000/reporting/notifications/D4?prepared=2026-11-02' -H 'X-User: dan' -H 'X-Role: compliance_officer'
```

The draft states the issue, the period, the number of reports affected and the planned cancellations and new
reports. It is marked "DRAFT - not sent". You decide, complete and submit it through the regulator's channel.

## Form 13F (quarter-end)

1. **Filing test.** The adviser files if its 13(f) securities were worth $100 million or more at any month-end of
   the year.
2. **Lines from the book.** One line per security, long positions only, added up across every fund the adviser
   manages, valued at the quarter-end close and rounded to the nearest dollar.
3. **Checks before you sign.** K1 schema (identifiers, amounts, duplicates); K2 reconciliation with the book of
   record (missing or extra lines, shares, values); K3 price check (does each line's value imply the market price?).
4. **Deadline.** 45 days after the quarter-end, moved to the next business day if it falls on a weekend or holiday.

A clean K1 does not mean the filing is right: K1 checks format. Sign only with K2 clean or explained.

## Who can do what

| Action | Roles |
| --- | --- |
| Read findings and drafts | Compliance analysts and officers, auditors (`reporting.read`) |
| Propose remediation | Compliance analysts and officers (`reporting.remediate`) |
| Approve a notification | Compliance officers (`reporting.notify.approve`) |
