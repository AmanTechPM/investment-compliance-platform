# Launch plan: trade surveillance

## Stages

| Stage | What happens | Exit gate |
| --- | --- | --- |
| 1. Data | Feeds connected with control totals; completeness checks live; history loaded | A month with no unexplained completeness exception |
| 2. Harness baseline | Planted cases written (by someone other than the model owner); harness run on history | Every clear case caught; results reviewed by the head of surveillance |
| 3. Parallel run (one month) | New detectors and the current system both run; analysts work the current system's alerts and sample the new | Every current-system alert either matched or explained; new-only alerts reviewed |
| 4. Calibration sign-off | Model owner proposes thresholds from sweeps, below-the-line review and tuning; approved per detector | Approval recorded with the harness results attached |
| 5. Cutover by detector | New detector becomes primary; current one switched off | Two months within capacity; no missed planted case in the monthly re-run |
| 6. Summaries | Checked summaries shown next to the evidence | Triage-time study shows improvement; analysts' feedback reviewed |

Cutover order: **crosses and wash trades** (simple, low volume, quick wins), **marking the close** (quarter-end
needs a rehearsal first), **trading ahead** (needs the watch-list process aligned), **front-running** (needs broker
feeds complete for all employees), **spoofing** last (highest volume, most calibration).

## Calibration governance

- Every change to a threshold is a request with the harness results for old and new values attached.
- Tuning proposes; the model owner decides, within policy limits set by compliance.
- The harness is re-run monthly, and whenever a feed or a detector changes.
- Annual independent review by model risk or internal audit, with new planted cases.

## Training

Analysts: the alert types, what the evidence fields mean, how to write a closure rationale, when to escalate.
Supervisors: four eyes on cases, closure sampling, calibration requests. See the [training deck](training-deck.md).

## Rollback

During stage 5 the current system stays licensed and runnable for one more month per detector; switching back is a
configuration change. The harness keeps running on both.
