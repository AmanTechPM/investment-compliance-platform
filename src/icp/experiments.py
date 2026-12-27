"""Benchmarks: run every product on the synthetic firm and write the results to ``reports/*.json``.

The README's result tables are generated from these files (``icp report``), never typed by hand. Everything here is
deterministic for a given seed except latency, which depends on the machine; ``icp bench --check`` re-runs the
benchmarks and fails if any other number in ``reports/`` has changed.
"""

from __future__ import annotations

import json
import os
import platform
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Any

from icp import __version__
from icp.ai.client import ChatClient, LLMConfig
from icp.core.entitlements import Principal, Role
from icp.disclosure.filings import FilingDesk
from icp.disclosure.monitor import DisclosureMonitor, MonitorConfig, score
from icp.pa import replay as pa_replay
from icp.pretrade import controls, shadow
from icp.pretrade.backtest import backtest
from icp.pretrade.drafting import VARIANTS, Evaluator, LLMDrafter, ReferenceDrafter
from icp.pretrade.engine import LEGACY, NEW
from icp.pretrade.rollout import assess
from icp.radar import corpus, extract, inventory, triage
from icp.reporting import factory, thirteenf
from icp.reporting.identifiers import REPORTING_ENTITY
from icp.scenario import Scenario, build_scenario
from icp.strategy import evidence as strategy_evidence
from icp.strategy import model as strategy_model
from icp.strategy import roadmap as strategy_roadmap
from icp.surveillance import detectors, harness, summaries
from icp.surveillance.simulate import EMPLOYEES, simulate_month

REPORTS = Path("reports")
PLANTED_ORDER_TAGS = (
    "P1 restricted issuer via ADR",
    "P1 restricted issuer via option",
    "P1 restricted issuer via CDS",
    "P1 restricted issuer via convertible",
    "P2 open orders",
    "P3 shares-outstanding source",
    "P4 rounding",
    "P5 rule effective date",
    "P6 grey list",
)
VOLATILE = {"latency_ms", "environment"}


def _model_client() -> ChatClient | None:
    config = LLMConfig.from_env()
    return ChatClient(config) if config else None


def _scenario_facts(sc: Scenario) -> dict[str, Any]:
    days = sc.history.days
    return {
        "seed": sc.seed,
        "period": f"{days[0]} to {days[-1]}",
        "trading_days": len(days),
        "issuers": len(sc.ref.issuers),
        "instruments": len(sc.ref.instruments),
        "funds": len(sc.ref.funds),
        "rules": len(sc.rulebook),
        "orders": len(sc.history.orders),
        "orders_filled": sum(s == "filled" for s in sc.history.status.values()),
    }


# ---------------------------------------------------------------------------------------------- project 1
def pretrade(sc: Scenario) -> dict[str, Any]:
    report = shadow.Shadow(sc).run()
    after = shadow.Shadow(sc, known=(*shadow.KNOWN_DIFFERENCES, shadow.EFFECTIVE_DATES)).run()
    planted = []
    for d in report.disagreements:
        if d.order.tag in PLANTED_ORDER_TAGS:
            planted.append(
                {
                    "order": d.order.tag,
                    "date": d.order.trade_date.isoformat(),
                    "fund": d.order.fund_id,
                    "legacy": d.live.outcome.label,
                    "new": d.new.outcome.label,
                    "category": d.category,
                    "explained_by": d.explained_by,
                    "rules": d.new.rule_ids() or d.live.rule_ids(),
                }
            )
    stories = Counter(
        (d.order.tag, d.new.outcome.label, d.category) for d in report.disagreements if d.order.tag.startswith("S")
    )
    rollout_before, rollout_after = assess(report), assess(after)
    backtests = []
    for title, rule_id, key, values in (
        ("GEF single-issuer limit (% of NAV)", "GEF-ISSUER-10", "max_pct_nav", [10.0, 8.0, 6.0, 5.0, 4.0, 3.5]),
        ("Single-order notional limit (USD)", "FIRM-FAT-FINGER", "max_usd", [250e6, 100e6, 50e6, 25e6, 10e6]),
    ):
        rows = []
        for value in values:
            result = backtest(sc, sc.rulebook.with_changes(rule_id, params={key: value}))
            summary = result.summary()
            rows.append(
                {
                    "value": value,
                    "orders_checked": summary["orders_checked"],
                    "orders_changed": summary["orders_changed"],
                    "of_which_filled": sum(c["filled"] for c in result.changed),
                    "notional_usd_affected": summary["notional_usd_affected"],
                }
            )
        backtests.append({"change": title, "rule": rule_id, "rows": rows})
    evaluator = Evaluator(sc)
    drafters = [evaluator.run(d).summary() for d in (ReferenceDrafter(), *VARIANTS)]
    harmless = {v.name for v in VARIANTS if v.harmless}
    for row in drafters:
        row["harmless_difference"] = row["drafter"] in harmless
    client = _model_client()
    model = evaluator.run(LLMDrafter(client)).summary() if client else None
    return {
        "scenario": _scenario_facts(sc),
        "shadow": {
            "orders": report.orders,
            "replay_mismatches": len(report.replay_mismatches),
            "disagreements": len(report.disagreements),
            "by_category": report.by_category(),
            "by_difference": report.by_difference(),
            "filled_but_new_blocks": len(report.filled_but_blocked()),
            "blocked_but_new_passes": len(report.blocked_but_passed()),
            "new_warnings": len(report.new_warnings()),
            "new_engine_outcomes": dict(report.new_outcomes),
            "latency_ms": report.latency_ms,
        },
        "planted_orders": planted,
        "storyline_disagreements": [
            {"storyline": t, "new": o, "category": c, "orders": n} for (t, o, c), n in sorted(stories.items())
        ],
        "rollout": {
            desk: {
                "orders": v["orders"],
                "disagreements": v["disagreements"],
                "unexplained": v["unexplained"],
                "before_root_cause": v["eligible_stage"],
                "blockers": v["blockers"],
                "after_root_cause": rollout_after[desk]["eligible_stage"],
            }
            for desk, v in rollout_before.items()
        },
        "controls": {
            "preventive": [controls.preventive(sc, sc.engine(s)) for s in (LEGACY, NEW)],
            "detective_fills_in_restricted_issuers": controls.detective(sc),
        },
        "backtests": backtests,
        "drafting": {
            "clauses": len(evaluator.clauses),
            "checkable": sum(c.expected is not None for c in evaluator.clauses),
            "drafters": drafters,
            "model": model,
        },
    }


# ---------------------------------------------------------------------------------------------- project 2
def disclosure(sc: Scenario) -> dict[str, Any]:
    production = DisclosureMonitor(sc.ref, sc.history, sc.shares)
    truth = production.run("truth")
    vendors = []
    for calendar in (False, True):
        monitor = DisclosureMonitor(sc.ref, sc.history, sc.shares, MonitorConfig(calendar=calendar))
        for source in ("vendor_a", "vendor_b", "reconciled", "dual"):
            run = monitor.run(source)
            result = score(truth, run)
            vendors.append(
                {
                    "source": source,
                    "corporate_action_calendar": calendar,
                    "missed": len(result["missed"]),
                    "false": len(result["false"]),
                    "for_review": len(run.reviews),
                    "errors": sorted(
                        {f"{o.regime} {o.issuer_id} {o.event_date}" for o in result["missed"] + result["false"]}
                    ),
                }
            )
    obligations = [
        {
            "event_date": o.event_date.isoformat(),
            "regime": o.regime,
            "kind": o.kind,
            "issuer": o.issuer_id,
            "group": o.group,
            "pct": o.pct,
            "deadline": o.deadline.strftime("%Y-%m-%d %H:%M %Z"),
            "cause": o.cause,
            "detail": o.detail,
            "public": o.public,
            "hard_limit": o.hard_limit,
        }
        for o in truth.obligations
    ]
    from icp.core.approvals import ApprovalQueue
    from icp.core.audit import AuditLog

    desk = FilingDesk(production, ApprovalQueue(AuditLog()))
    sample = next(o for o in truth.obligations if o.regime == "US 13G" and o.cause == "corporate action")
    draft = desk.draft(sample, Principal("analyst-1", Role.COMPLIANCE_ANALYST))
    return {
        "obligations": {
            "total": len(obligations),
            "by_regime": dict(Counter(o["regime"] for o in obligations)),
            "rows": obligations,
        },
        "vendors": vendors,
        "data_exceptions": len(production.data_exceptions()),
        "sample_draft": draft.render(),
    }


# ---------------------------------------------------------------------------------------------- project 3
def surveillance(sc: Scenario) -> dict[str, Any]:
    data = simulate_month(sc)
    run = detectors.run(data)
    alerts = run.alerts()
    client = _model_client()
    writers = [summaries.evaluate(w, alerts, data) for w in (summaries.TemplateWriter(), *summaries.FAULTY)]
    return {
        "dataset": {
            "days": len(data.days),
            "instruments": len(data.instruments),
            "order_events": len(data.orders),
            "executions": len(data.executions),
            "market_data_bars": sum(len(v) for v in data.bars.values()),
            "personal_account_trades": len(data.pa_trades),
            "planted_cases": len(data.cases),
            "planted_by_pattern": dict(Counter(c.pattern for c in data.cases)),
            "planted_subtle": sorted(c.id for c in data.cases if c.strength == "subtle"),
        },
        "cases": [
            {
                "id": c.id,
                "pattern": c.pattern,
                "strength": c.strength,
                "day": c.day.isoformat(),
                "instrument": data.symbols[c.instrument_id],
                "description": c.description,
            }
            for c in data.cases
        ],
        "defaults": {"calibration": run.calibration, "scorecard": harness.scorecard(data, alerts)},
        "sweeps": {d: harness.sweep(data, run, d) for d in detectors.DETECTORS},
        "below_the_line": harness.below_the_line(data, run),
        "tuning": [harness.tune(data, run, capacity) for capacity in (20, 30, 40, 80, 120)],
        "policy_limits": harness.POLICY_LIMITS,
        "outages": harness.outage_experiments(data),
        "summaries": {
            "writers": writers,
            "model": summaries.evaluate(summaries.LLMWriter(client), alerts, data) if client else None,
        },
    }


# ---------------------------------------------------------------------------------------------- project 4
def reporting(sc: Scenario) -> dict[str, Any]:
    run = factory.run_quarter(sc)
    result = factory.evaluate(run)
    days = sorted(run.produced)
    defects = result.pop("defects")
    controls_named = result.pop("controls")
    return {
        "scope": {
            "reporting_entity": REPORTING_ENTITY,
            "period": f"{days[0]} to {days[-1]}",
            "trading_days": len(days),
            "funds": sorted({o.fund_id for o in run.sources.fills()}),
        },
        "transactions": result,
        "controls": {"existing": list(factory.EXISTING), "names": controls_named},
        "defects": defects,
        "summary": {
            "defects": len(defects),
            "found_by_existing_controls": sum(d["found_by_existing_controls"] for d in defects),
            "found_by_any_control": sum(bool(d["detected_by"]) for d in defects),
        },
        "remediation": [vars(r) for r in factory.remediation(run)],
        "notification_draft": factory.notification("D4", run, prepared=date(2026, 11, 2)),
        "thirteenf": thirteenf.evaluate(sc),
    }


# ---------------------------------------------------------------------------------------------- project 5
def radar(_: Scenario) -> dict[str, Any]:
    items = corpus.load_items()
    rd = triage.Radar()
    reference = extract.ReferenceExtractor()
    triaged, threads = rd.run(items, reference)
    pipelines = [{"pipeline": reference.name, **triage.evaluate(triaged, threads)}]
    for variant in extract.VARIANTS:
        pipelines.append({"pipeline": variant.name, **triage.evaluate(*rd.run(items, variant))})
    pipelines.append({"pipeline": "no threading", **triage.evaluate(*rd.run(items, reference, threading=False))})
    client = _model_client()
    model = None
    if client:
        llm = extract.LLMExtractor(client)
        model = {"pipeline": llm.name, **triage.evaluate(*rd.run(items, llm))}
    return {
        "as_of": corpus.AS_OF.isoformat(),
        "corpus": {
            "items": len(items),
            "real": sum(not i.synthetic for i in items),
            "synthetic": sum(i.synthetic for i in items),
            "by_source": dict(sorted(Counter(i.source for i in items).items())),
        },
        "profile": [
            {
                "entity": e.name,
                "jurisdiction": e.jurisdiction,
                "supervision": e.supervision,
                "topics": list(e.exposures),
            }
            for e in inventory.PROFILE
        ],
        "inventory": {
            "controls": len(rd.controls),
            "by_product": dict(sorted(Counter(c.product for c in rd.controls.values()).items())),
            "requirement_tests": len(rd.requirements),
        },
        "pipelines": pipelines,
        "register": triage.register(threads),
        "status_counts": triage.status_counts(threads),
        "remediation": triage.remediate_ownership_limit(rd, items, reference),
        "model": model,
    }


# ---------------------------------------------------------------------------------------------- project 6
def pa(sc: Scenario) -> dict[str, Any]:
    data = simulate_month(sc)
    month = pa_replay.build_month(sc, data)
    run = pa_replay.replay(month)
    sample_trade = next(t for t, c in month.trade_flags.items() if c == "FR-1")
    sample = run.decisions[month.request_for[sample_trade]]
    employee = Principal(sample.request.employee, Role.EMPLOYEE)
    return {
        "month": {
            "period": f"{data.days[0]} to {data.days[-1]}",
            "employees": len(EMPLOYEES),
            "broker_feed_trades": len(month.trades),
            "requests": len(month.requests),
            "planted": len(month.planted),
        },
        "default_policy": pa_replay.evaluate(month),
        "policies": pa_replay.compare_policies(month),
        "views": {
            "planted_case": "FR-1",
            "employee": sample.view(employee),
            "compliance": sample.view(Principal("analyst-1", Role.COMPLIANCE_ANALYST)),
        },
    }


# ---------------------------------------------------------------------------------------------- project 7
EVIDENCE = ("pretrade", "disclosure", "surveillance", "reporting", "radar", "pa")


def strategy(sc: Scenario, reports: dict[str, Any]) -> dict[str, Any]:
    """Build-or-buy decisions scored on the other products' measured evidence and the stated assumptions."""
    inputs = strategy_model.load()
    decisions = strategy_model.evaluate(inputs, strategy_evidence.gather(reports, sc))
    return {
        "inputs": {
            "years": inputs.years,
            "weights": inputs.weights,
            "cost_unit": "one engineer-year, fully loaded",
            "assumptions": "src/icp/data/strategy.toml",
        },
        "decisions": decisions,
        "portfolio": strategy_model.portfolio(decisions),
        "roadmap": strategy_roadmap.plan(list(inputs.work), reports["radar"]["register"], inputs.roadmap),
    }


def _evidence(out: Path, fresh: dict[str, Any]) -> dict[str, Any]:
    """The other products' results: from this run when it produced them, otherwise from the reports on disk."""
    reports = {}
    for name in EVIDENCE:
        path = out / f"{name}.json"
        if name not in fresh and not path.exists():
            raise FileNotFoundError(f"{path} is missing: run `icp bench {name}` before `icp bench strategy`")
        reports[name] = fresh[name] if name in fresh else json.loads(path.read_text(encoding="utf-8"))
    return reports


def environment() -> dict[str, Any]:
    return {
        "package_version": __version__,
        "python": platform.python_version(),
        "platform": platform.platform(terse=True),
        "cpus": os.cpu_count(),
        "model_endpoint_configured": LLMConfig.from_env() is not None,
    }


BENCHES = {
    "pretrade": pretrade,
    "disclosure": disclosure,
    "surveillance": surveillance,
    "reporting": reporting,
    "radar": radar,
    "pa": pa,
    "strategy": strategy,  # runs last: it reads the others' results
}


def _strip(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k not in VOLATILE}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    return value


def bench(names: list[str] | None = None, out: Path = REPORTS, check: bool = False) -> list[str]:
    """Run benchmarks and write ``reports/<name>.json``; with ``check``, compare instead and return the differences."""
    sc = build_scenario()
    problems = []
    fresh: dict[str, Any] = {}
    for name in names or list(BENCHES):
        raw = strategy(sc, _evidence(out, fresh)) if name == "strategy" else BENCHES[name](sc)
        result = json.loads(json.dumps(raw, default=str))
        fresh[name] = result
        result["environment"] = environment()
        path = out / f"{name}.json"
        if check:
            if not path.exists():
                problems.append(f"{path} is missing")
            elif _strip(json.loads(path.read_text(encoding="utf-8"))) != _strip(result):
                problems.append(f"{path} differs from a fresh run")
        else:
            out.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, indent=2, sort_keys=False) + "\n", encoding="utf-8", newline="\n")
    return problems
