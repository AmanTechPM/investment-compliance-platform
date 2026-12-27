# User guide: personal-trading pre-clearance

For every employee, and for compliance analysts and the chief compliance officer. Examples use the synthetic month
(September 2026).

## Asking (every employee)

Ask before you trade, from a declared account, for the instrument, side and quantity:

```bash
curl -X POST localhost:8000/pa/requests -H 'X-User: emp-02' -H 'X-Role: employee' -H 'Content-Type: application/json' \
  -d '{"account": "PA-02", "instrument": "SYN-STK-02", "side": "buy", "quantity": 100, "at": "2026-09-15T11:00:00"}'
```

| Answer | What it means | What to do |
| --- | --- | --- |
| Approved for up to N until 23:59 today | You may trade up to N today | Trade today, no more than N. Tomorrow, ask again |
| No pre-clearance needed | The instrument is exempt (broad index funds, government bonds) | Trade; it still appears in your quarterly report |
| Pending compliance review | New issues and limited offerings need the chief compliance officer's approval | Wait for the decision |
| Not approved: … is on the restricted list | The issuer is restricted, including through ADRs and options | Do not trade |
| Not permitted by the code of ethics: … | Options on single stocks, CDS, futures, convertibles, and short sales are not allowed | Do not trade |
| Not approved: the minimum holding period is N days | You bought (or sold) within the holding period | Wait until the period has passed |
| Not approved at this time | One of several reasons that cannot be shared | Do not trade. Ask compliance if you need to, but do not ask again and again: repeated requests across many names are monitored |

The holding period is 30 days, and 60 days from 15 January 2027.

You can see your own requests at `GET /pa/requests/{id}`. You cannot see anyone else's.

## Reviewing (compliance analysts)

Compliance sees the same decision with its reasons:

| Reason | Detail shown to compliance |
| --- | --- |
| grey list, watch list | The list entry |
| firm order working | Which fund, which side, since when |
| firm traded recently | Which fund traded, and when |
| desk coverage | The employee's desk traded the issuer, and when |
| holding period | Bought or sold within the period |

Requests pending review (new issues, unknown instruments) need a decision. New issues and limited offerings go to the
chief compliance officer.

## After the trade

- **Breaks.** Each trade in the broker feeds is matched to an approval. A break is raised for a trade with no
  request, in an undeclared account, after a refusal, on a later day than the approval, larger than approved, or
  inside the holding period.
- **Look-forward reviews.** A trade followed within seven days by a fund trading the same issuer goes to compliance
  and surveillance. It may be innocent; it may call for unwinding the trade.
- **Probing.** Refusals for many different issuers within five trading days raise a case. Talk to the employee
  first: they may simply not know the policy.
- **Attestations.** Quarterly transaction reports are due 30 days after the quarter-end. The tracker lists late and
  missing reports, trades in the feeds left out of a report, and holdings reports more than a year old.

## Who can do what

| Action | Roles |
| --- | --- |
| Ask for pre-clearance (own declared accounts only) | Every employee (`pa.request`) |
| See reasons, work breaks and findings | Compliance analysts and officers, auditors (`pa.review`) |
| Approve exceptions and new issues | Compliance officers (`pa.exception.approve`) |
