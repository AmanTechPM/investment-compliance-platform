# AI governance

AI appears in three places, each as an assistant to a person and each behind checks written in ordinary code.

## Inventory

| Use | Where | What the model does | What decides | Fallback |
| --- | --- | --- | --- | --- |
| Rule drafting | `pretrade/drafting.py` | Proposes a rule (or declines) from one clause of an offering document or policy | A compliance officer approves the rule change; the behavioural evaluation is attached | Analyst writes the rule |
| Alert summaries | `surveillance/summaries.py` | Restates an alert's evidence in a few sentences | The analyst, reading the evidence | The template summary |
| Regulatory triage | `radar/extract.py` | Reads a publication and proposes its document type, dates, jurisdiction and topics | Grounding checks; the analyst signs off the triage; requirement tests decide readiness | The reference extractor |

No model is needed to run anything. A model is used only when `ICP_LLM_BASE_URL` and `ICP_LLM_MODEL` are set, through
an OpenAI-compatible client (`ai/client.py`) with temperature 0.

## Controls

### Rule drafting

1. **Schema.** A draft must pass the same validation as any rule: known type, required parameters, percentages in
   range, a citation (the clause itself), effective dates in order.
2. **Behaviour.** The draft and the expected rule are run on probe orders: 0.05 percentage points either side of each
   limit, both sides of each effective date, every fund in and out of scope, inside and outside each exclusion.
   One differing outcome fails the draft.
3. **Declining.** Clauses that are duties, processes or aims must be declined; drafting a rule for them is a failure.
4. **Approval.** A draft becomes a rule only through `RuleChangeQueue` (maker-checker, `rules.approve`).
5. **Evaluation set.** Twenty clauses in `data/mandate_clauses.toml`, sixteen checkable and four not; six faulty
   drafters show the evaluation catches unit errors, dropped exclusions, wrong scope, ignored dates, wrong severity
   and failure to decline; one harmless variant shows it does not punish differences in form.

### Alert summaries

1. **Numbers.** Every number in a summary must be one of the alert's figures at the precision written (identifiers,
   dates and times are checked separately). "About 50,000" for 46,200 fails.
2. **Key facts.** Each detector lists the facts a summary must contain (for spoofing: the number and size of the
   cancelled orders, the executed quantity, the cancel speed and the ratio).
3. **No conclusions.** Phrases that judge ("is spoofing", "clearly market abuse", "should be reported") fail.
4. **Fallback.** A summary that fails any check is replaced by the template; the analyst always sees the evidence.
5. **Evaluation.** Four faulty writers (an invented figure, loose rounding, a dropped sentence, a conclusion) show what
   the checks catch.

### Regulatory triage

1. **Dates must be written in the item.** A date the model returns is kept only if the same date appears in the
   item's title or text. A plausible date that is not there is dropped.
2. **Vocabulary.** Document types, jurisdictions and topics must come from fixed lists; anything else is dropped.
3. **Review on any drop.** If anything is dropped, or the call fails, the item's status is "review" and a person
   triages it. An ungrounded answer never sets a date or a status.
4. **Status is not the model's.** Applicability, mapping and threading are deterministic. Readiness comes only from
   requirement tests run against the platform.
5. **Evaluation.** The twenty-item corpus with signed-off triage. Two variants (first date taken as the effective
   date; topics from the title only) and a run without threading show what each part of the pipeline is for.

## Model risk management

| Practice | How it applies |
| --- | --- |
| Inventory and ownership | All three uses listed above; product owner and model owner named per deployment |
| Validation before use | The evaluations above, per model and version, results stored in `reports/` |
| Monitoring | Share of drafts approved unchanged; share of summaries failing checks; analyst feedback |
| Change control | A new model or prompt version is a change: re-run the evaluations, compare, approve |
| Limitations | Evaluation sets are small and synthetic; passing them is necessary, not sufficient |

## Data handling

- Only synthetic data is sent in this repository. In production the endpoint must be an approved internal deployment
  or a vendor under the firm's data-processing terms; no client, position or personal data leaves the firm otherwise.
- Prompts contain the clause, the alert's evidence or the publication, nothing else. No personal-account data is sent for summaries in
  production unless the deployment is approved for it.
- Requests and responses are logged with the model name and version for audit.

## What AI is not used for

Deciding whether an order may trade, whether a filing is due, whether an alert is abuse, whether an employee may
trade, whether a regulatory change is ready, or whether to report anything to a regulator.
