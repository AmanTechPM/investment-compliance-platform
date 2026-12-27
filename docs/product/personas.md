# Personas

Composite personas for the synthetic firm. Each lists what the person needs from the platform and what would make
them stop trusting it.

## Priya, portfolio manager (global equity)

- **Wants**: to know in a second whether an order can go, and if not, what to change.
- **Frustrations today**: blocks with no explanation; finding out about a breach from compliance the next morning.
- **Must never**: learn from a block message that an issuer is on the grey list.
- **Loses trust if**: a block is wrong twice in a week, or the engine slows the order path.
- **Products**: 1 (decisions, overrides), 2 (headroom warnings).

## Marco, trader (macro)

- **Wants**: futures limits checked against the firm's aggregated position, not just his account.
- **Frustrations today**: position limits tracked in a spreadsheet after the close.
- **Loses trust if**: an independent controller's account is aggregated outside the spot month, or not aggregated in it.
- **Products**: 1, 2.

## Aisha, compliance analyst (advisory)

- **Wants**: to change a list or a rule in minutes, with a preview of its effect, and answer "why was this blocked?"
  from one screen.
- **Frustrations today**: rules in code; tickets to engineering for every limit change.
- **Loses trust if**: a change takes effect on merge instead of its effective date, or a removal goes through with one
  approval.
- **Products**: 1 (lists, rules, backtests, drafting), 6 (pre-clearance reviews and breaks).

## Daniel, compliance officer

- **Wants**: approvals with the evidence attached; desk cutover decisions he can defend to the board and a regulator.
- **Frustrations today**: approving changes from e-mail threads.
- **Loses trust if**: anything bypasses four eyes, or the audit trail cannot reconstruct a decision.
- **Products**: all.

## Mei, regulatory reporting analyst

- **Wants**: every filing due, with the holding behind it and the right deadline, and vendor disagreements put in
  front of her before they cause a wrong filing. For transaction reports: each morning, which reports are missing,
  wrong or late, grouped by cause.
- **Frustrations today**: deadlines computed by hand across five calendars; one vendor; transaction reporting errors
  found by the regulator's data-quality queries months later.
- **Loses trust if**: a deadline is wrong once, or a reconciliation break cannot be traced to its source record.
- **Products**: 2, 4.

## Tom, surveillance analyst

- **Wants**: alerts he can triage quickly, with the story of the alert in front of him.
- **Frustrations today**: hundreds of spoofing alerts from the systematic fund's quoting.
- **Loses trust if**: a summary states a number that is not in the evidence.
- **Products**: 3.

## Grace, head of surveillance (model owner)

- **Wants**: evidence that each detector works, thresholds she can defend, alerts within her team's capacity.
- **Frustrations today**: annual calibration reviews that look at volumes, not at what the alerts catch.
- **Loses trust if**: an outage goes unnoticed, or tuning quietly overfits.
- **Products**: 3 (harness), 5 (owner of the surveillance changes on the register).

## Lena, regulatory change analyst

- **Wants**: one register of every change that applies to the firm, with an owner, a date and the controls it touches;
  extensions that update the date automatically.
- **Frustrations today**: a spreadsheet fed by newsletters; the same change logged three times; "implemented" because
  someone said so.
- **Loses trust if**: an applicable change is missed, or an item shows ready while the control still does the old thing.
- **Products**: 5.

## Ravi, operations analyst (any employee)

- **Wants**: to know in seconds whether he may buy a share for himself, and for how long the answer holds.
- **Frustrations today**: e-mailing compliance and waiting half a day; answers that differ by analyst.
- **Must never**: learn from a refusal that the firm is trading a name or that an issuer is on the grey list.
- **Loses trust if**: the same request gets different answers, or a refusal feels like an accusation.
- **Products**: 6.

## Sam, internal auditor

- **Wants**: to pick any decision, filing or case and reconstruct it: inputs, rule version, approvals.
- **Loses trust if**: the audit chain cannot be verified, or evidence lives outside the platform.
- **Products**: all (read-only).
