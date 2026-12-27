# User guide: trade surveillance

For surveillance analysts, supervisors and the model owner. Examples use the synthetic month (September 2026).

## Working alerts (analysts)

`GET /surveillance/alerts` returns every alert with its evidence, a summary, and whether the summary passed its
checks. Filter by detector with `?detector=spoofing`.

Each alert has:

| Field | Meaning |
| --- | --- |
| Detector | Which pattern it matched |
| Account, instrument, day | Where |
| Score | The value compared with the threshold (for example, cancelled quantity ÷ executed quantity) |
| Evidence | The features and timestamps the detector computed |
| Summary | A few sentences restating the evidence; every number in it has been checked against the evidence |

### Close or escalate

- **Close** when the evidence has an innocent explanation you can state, for example a systematic fund's two-sided
  quoting. The rationale must be at least 20 characters and should make sense to an auditor.
- **Escalate** to a case when you cannot explain it, or when several alerts point the same way. A case can hold
  several alerts.

```bash
curl -X POST localhost:8000/surveillance/alerts/AL-00001/close -H 'X-User: ana' -H 'X-Role: surveillance_analyst' \
  -H 'Content-Type: application/json' -d '{"rationale": "Two-sided quoting by the systematic fund; no layering"}'
```

Never close alerts in bulk. If a detector produces many alerts you close for the same reason, tell the model owner:
that is a calibration question.

### Reading the summaries

Summaries state facts only. They never say whether something is abusive and never recommend an outcome. If a summary
failed its checks, you see the template version instead. Always read the evidence too.

## Cases (supervisors)

A supervisor who did not open a case closes it with one of: no further action; referred to compliance; suspicious
transaction and order report drafted. The rationale is required. Every step is in the audit chain.

## Calibration (model owner)

Run the harness:

```python
from icp.scenario import build_scenario
from icp.surveillance.simulate import simulate_month
from icp.surveillance import detectors, harness

data = simulate_month(build_scenario())
run = detectors.run(data)
print(harness.scorecard(data, run.alerts()))
print(harness.sweep(data, run, "spoofing"))
print(harness.below_the_line(data, run))
print(harness.tune(data, run, capacity=40))
```

How to read the results:

- **Sweep**: as a threshold rises, alerts fall; watch where planted cases start to drop out.
- **Below the line**: candidates just short of the threshold. A planted case here argues for lowering it; a miss that
  does not appear here at all is a design problem (for example a time window), not a threshold problem.
- **Tuning**: the best thresholds within an alert budget, inside the policy limits compliance sets. It overfits if
  left unconstrained, which is why the limits exist.
- **Outage experiments**: which planted cases each outage would hide, and whether the completeness check notices.

Propose a change with `CalibrationChanges.propose(...)`, attaching the harness results. A supervisor or compliance
officer approves it.

## Data completeness (data engineering and the model owner)

Every source sends a control total per day. The completeness check compares it with what arrived, and checks each
instrument's market data for missing minutes. Treat any exception as an incident: until it is resolved, the
detectors that use that feed cannot be relied on for that day.
