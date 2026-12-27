# User guide: pre-trade compliance

For traders and portfolio managers, compliance analysts, and compliance officers. Examples use the synthetic firm;
run `icp serve` and open `http://127.0.0.1:8000/docs` to try them.

## For traders and portfolio managers

### What happens to your order

Before an order leaves the order management system it is checked against every rule that applies to the fund that
day. You get one of four results:

| Result | Meaning | What to do |
| --- | --- | --- |
| **Pass** | Nothing applies | Nothing |
| **Warn** | The order may go, but something needs attention, such as a reporting threshold it will cross | Go ahead if you intend it; compliance is informed |
| **Review** | Held for compliance review | Wait; a compliance officer will contact you. Do not resubmit or split the order |
| **Block** | The order would break a rule | Change the order, or ask for an override if the rule allows one |

### Reading a block

The message tells you what the problem is in plain words, for example:

```text
Blocked: Orchardine Petroleum is on the restricted list
```

Restrictions apply to the issuer in every instrument: shares, ADRs, options, convertibles and CDS. If the shares are
restricted, so is everything else that gives exposure to the issuer.

For limits, the message shows the numbers, for example the exposure the order would create as a share of the fund's
NAV and the limit. Limits count today's other orders that are still working, so an order can be blocked even though
the fund's position at last night's close was well below the limit.

### "Held for compliance review"

This message deliberately gives no reason. Do not ask the desk or speculate about why: the reason itself can be
confidential. A compliance officer reviews the order and contacts you.

### Overrides

Some blocks, such as the single-order size limit, can be overridden with a compliance officer's approval. Request one
with a reason (at least ten characters, written for an auditor). Hard limits, such as the restricted list or legal
holding limits, cannot be overridden by anyone.

### If you think a block is wrong

Contact the compliance analyst on call with the order id. Every decision records the rule version, the list entry and
the positions it used, so the analyst can see exactly why.

## For compliance analysts

### Maintaining the lists

- **Restricted**: trading prohibited, visible to everyone.
- **Watch**: trading allowed, surveilled after the fact (product 3); visible to compliance and surveillance.
- **Grey**: the most sensitive; visible only to compliance officers and auditors. Orders are held for review with a
  generic message.

Adding an entry is a request with a reason, effective date and issuer; a compliance officer approves it. Removing an
entry needs two compliance officers' approvals, because lifting a restriction by mistake is the costlier error.

### Changing a rule

1. Edit the rule in `src/icp/data/rulebook.toml` on a branch: parameters, effective dates, citation, and increase the
   version.
2. Run `icp rules validate`. A rule without a citation, with a percentage outside 0 to 100, or with an unknown
   parameter fails.
3. Run the backtest for the change and attach it to the request:

   ```python
   from icp.scenario import build_scenario
   from icp.pretrade.backtest import backtest

   sc = build_scenario()
   proposed = sc.rulebook.with_changes("GEF-ISSUER-10", params={"max_pct_nav": 8.0})
   print(backtest(sc, proposed).summary())
   ```

4. A compliance officer approves; the change takes effect on its effective date, not on merge.

### Drafting a rule from an offering document

The drafting tool proposes a rule from a clause, or declines when the clause is a duty, a process or an aim that
cannot be checked on an order. Treat every draft as a junior colleague's work: check the scope (which funds), any
exclusions, the effective dates, and whether the clause is a prohibition or only asks for a notification. The tool's
evaluation (`icp bench pretrade`) shows which kinds of mistakes it catches.

### Investigating a disagreement in shadow mode

Each disagreement between the legacy and new engines carries a category:

| Category | What to do |
| --- | --- |
| New control | Confirm the new rule is intended; sign off the category for the desk |
| Intended change | Confirm with the desk that the behaviour change is understood |
| Data difference | Check which data source is right; raise a data exception if the vendor is wrong |
| Legacy defect | Document it; it is a reason to move, not a blocker |
| Combination | Read the two differences listed; usually both already signed off |
| Unexplained | Investigate before the desk moves on. Find the behaviour, document it as a known difference, re-run shadow |

## For compliance officers

- **Approvals**: you cannot approve your own request. Check the evidence attached (backtest, evaluation, reason).
- **Overrides**: approve only overridable rules, for the specific order, with a reason that will make sense to an
  auditor in two years.
- **Desk gates**: `icp.pretrade.rollout.assess` lists each desk's eligible stage and what is blocking it.
- **Audit**: every approval, list change and override is in the hash-chained audit log; `GET /audit/verify` checks it.

## Glossary

| Term | Meaning |
| --- | --- |
| Look-through | Treating an ADR, option, convertible or CDS as exposure to its issuer |
| Open orders | Orders accepted today that have not yet been counted in the overnight position |
| Shadow mode | Running the new engine on live orders without letting it decide |
| Effective date | The first day a rule applies; rules also have an end date when they lapse |
