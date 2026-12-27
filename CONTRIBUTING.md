# Contributing

## Setup

```bash
python -m venv .venv
. .venv/bin/activate     # on Windows: .venv\Scripts\activate
pip install -e ".[dev,serve]"
make check
```

## Rules of the repository

1. **Numbers come from code.** Never type a result into a README. Results sit between `<!-- BEGIN name -->` and
   `<!-- END name -->` markers. Change the code, run `icp bench` and `icp report`, and commit `reports/` with the
   change. CI fails if a table and its report disagree, or if a fresh benchmark run
   differs from `reports/` (latency aside).
2. **Synthetic data only.** No real issuer names, identifiers, people or firms. ISINs use the `ZZ` prefix, LEIs the
   `ZZZZ` prefix, and domains end in `.example`. Summarise publications in your own words and link the source.
3. **Rules and regimes carry citations.** A rule in `rulebook.toml` needs a `source`. A regime change updates
   `docs/regulatory-sources.md` and adds a test on a worked example.
4. **Maker-checker stays.** Anything that changes what the platform enforces goes through `ApprovalQueue`.
5. **AI output is checked by code.** A new AI feature needs a deterministic fallback and an evaluation with faulty
   variants that the checks catch (see `docs/ai-governance.md`).
6. **"Ready" means a test passes.** A regulatory change becomes ready only through a requirement test in
   `radar/inventory.py`, never by editing its expected triage.
7. **Evidence and assumptions stay apart.** In the strategy model, evidence comes only from benchmark output;
   assumptions live only in `data/strategy.toml`, each option with a `note`.

## Before opening a pull request

```bash
make check      # lint, format check, tests with coverage (85% minimum), README tables, rulebook, reproducible benchmarks
make security   # bandit and pip-audit
```

Use the pull request template: what changed, why, and which results moved.
