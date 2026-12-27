# Launch plan: regulatory reporting factory

## Stages

| Stage | What happens | Exit gate |
| --- | --- | --- |
| 1. Golden sources | Owners named for the fund master, LEI registry feed, instrument reference data, order system and calendars; extracts stored daily | Every reported field mapped to a source with an owner |
| 2. Shadow on last quarter | Expected reports derived; C3 to C6 run over the quarter as it ran; findings grouped by root cause | Each root cause explained, owned and sized; head of reporting signs off the list |
| 3. Remediation | Back-reporting for each root cause; errors and omissions notifications drafted and approved | Cancellations and resubmissions pass validation and reconciliation; notifications sent by compliance |
| 4. Controls live | C3 and C4 at 07:00 on T+2, C5 with each batch, C6 daily, C7 daily | One month with every finding worked within two working days |
| 5. Form 13F | Filing test, book lines, K1 to K3 on the next quarter-end, two weeks before the deadline | Compliance officer signs the filing with the reconciliation attached |
| 6. Regime change | Field mapping and scope for the FCA's new rules, effective-dated to 3 April 2028 | Requirement test passes in the change radar; parallel run of old and new formats |

Stage 2 is the one that wins support. Showing the head of reporting, on the firm's own last quarter, which errors
the current process missed and for how long makes the case for stage 4 without argument.

## Working the findings

- Findings are grouped by root cause before anyone looks at single reports. A scope table missing three issuers is
  one finding with hundreds of reports, not hundreds of findings.
- Each root cause gets an owner in operations or data engineering, a fix date, and a back-reporting plan.
- A compliance officer decides on each notification and approves it. The platform drafts; it never sends.

## Training

Reporting analysts: the controls, the morning routine, working a break, back-reporting. Compliance officers:
notifications and the 13F sign-off. See the [training deck](training-deck.md) and the [user guide](user-guide.md).

## Rollback

The current submission process does not change during stages 2 to 4: the factory reads what was sent and adds
controls around it. Switching a control off returns the team to today's process with nothing else affected.
