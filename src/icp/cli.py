"""Command line: ``icp demo``, ``icp bench``, ``icp report``, ``icp rules validate``, ``icp serve`` and ``icp token``."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING

from icp.core.entitlements import Principal, Role

if TYPE_CHECKING:
    from icp.scenario import Scenario
    from icp.surveillance.data import SurveillanceData


def demo() -> None:
    from icp.disclosure.monitor import DisclosureMonitor
    from icp.pretrade.shadow import Shadow
    from icp.scenario import build_scenario
    from icp.surveillance import detectors, harness
    from icp.surveillance.simulate import simulate_month
    from icp.surveillance.summaries import TemplateWriter, check, facts

    sc = build_scenario()
    trader, officer = Principal("trader-us-1", Role.TRADER), Principal("officer-1", Role.COMPLIANCE_OFFICER)
    engine = sc.engine()
    print("SYNTHETIC DATA ONLY. Nothing here is legal advice.\n")
    print("1. Pre-trade compliance")
    for tag in ("P1 restricted issuer via ADR", "P6 grey list"):
        order, book, working = next(x for x in sc.replay() if x[0].tag == tag)
        decision = engine.check(order, book, working)
        inst = sc.ref.instruments[order.instrument_id]
        print(
            f"   {order.trade_date} {order.fund_id} {order.side.value} {order.quantity:,} {inst.symbol}: {decision.outcome.label}"
        )
        for who in (trader, officer):
            for result in decision.view(who)["results"]:
                print(f"     {who.role.value:18s} sees: {result['rule'] or '(no rule shown)'}: {result['message']}")
    report = Shadow(sc).run()
    print(
        f"   Shadow mode over {report.orders:,} orders: {len(report.disagreements)} disagreements {report.by_category()}"
    )
    print("\n2. Disclosure and position limits")
    run = DisclosureMonitor(sc.ref, sc.history, sc.shares).run("reconciled")
    for o in [o for o in run.obligations if o.issuer_id in ("US29", "US23", "IN07", "SWH", "UK02")][:6]:
        print(
            f"   {o.event_date} {o.regime:16s} {o.kind:34s} {o.issuer_id:5s} due {o.deadline:%Y-%m-%d %H:%M %Z} ({o.cause})"
        )
    print("\n3. Trade surveillance (September 2026)")
    data = simulate_month(sc)
    alerts = detectors.run(data).alerts()
    card = harness.scorecard(data, alerts)
    for name, row in card.items():
        if name != "all":
            print(f"   {name:14s} {row['alerts']:3d} alerts, planted caught {len(row['caught'])}/{row['cases']}")
    first = next(a for a in alerts if a.detector == "spoofing" and any(a.event_ids & c.event_ids for c in data.cases))
    f = facts(first, data)
    summary = TemplateWriter().write(f)
    print(f"   {first.id}: {summary}\n   summary checks pass: {check(summary, f).passed}")
    tour_reporting(sc)
    tour_radar()
    tour_personal_trading(sc, data)
    tour_strategy(sc)
    print("\nNext: `icp bench` writes reports/*.json; `icp serve` starts the API.")


def tour_reporting(sc: Scenario) -> None:
    from icp.reporting import factory

    print("\n4. Regulatory reporting (UK transaction reports, July to October 2026)")
    result = factory.evaluate(factory.run_quarter(sc))
    for d in result["defects"]:
        control, day = min(d["detected_by"].items(), key=lambda kv: (kv[1], kv[0]))
        existing = "yes" if d["found_by_existing_controls"] else "no "
        print(f"   {d['defect']} first found by {control} on {day}, old controls found it: {existing}  {d['title']}")


def tour_radar() -> None:
    from icp.radar.corpus import AS_OF, load_items
    from icp.radar.extract import ReferenceExtractor
    from icp.radar.triage import Radar

    print(f"\n5. Regulatory change radar (as of {AS_OF})")
    for th in Radar().run(load_items(), ReferenceExtractor())[1]:
        if th.status == "open":
            print(
                f"   {th.id:4s} {th.lead.item.title[:58]:58s} {th.date_kind} {th.governing} ({th.days_remaining()} days)"
            )
            print(f"        {th.reason}")


def tour_strategy(sc: Scenario) -> None:
    from icp import experiments

    print("\n7. Strategy: build or buy, scored on the evidence above (assumptions in src/icp/data/strategy.toml)")
    try:
        result = experiments.strategy(sc, experiments._evidence(experiments.REPORTS, {}))
    except FileNotFoundError as exc:
        print(f"   {exc}")
        return
    for d in result["decisions"]:
        choice = next(o for o in d["options"] if o["id"] == d["recommended"])
        wins = d["wins_share"][d["recommended"]]
        print(f"   {d['product']}. {choice['short']:32s} wins {wins:.0%} of weight draws  ({d['title']})")
    rm = result["roadmap"]
    print(f"   Smallest team meeting every date that can be met, done by {rm['target']}: "
          f"{rm['smallest_team_meeting_dates_and_target']} engineers")  # fmt: skip


def tour_personal_trading(sc: Scenario, data: SurveillanceData) -> None:
    from icp.pa.replay import build_month, evaluate, replay

    print("\n6. Personal-trading pre-clearance (September 2026)")
    month = build_month(sc, data)
    result = evaluate(month)
    print(
        f"   {result['requests']} requests {result['outcomes']}; {result['planted_caught']}/{len(result['planted'])} planted breaches caught"
    )
    trade = next(t for t, c in month.trade_flags.items() if c == "FR-1")
    decision = replay(month).decisions[month.request_for[trade]]
    for who in (Principal(decision.request.employee, Role.EMPLOYEE), Principal("analyst-1", Role.COMPLIANCE_ANALYST)):
        view = decision.view(who)
        reasons = "; ".join(f"{r['rule']}: {r['detail']}" for r in view.get("reasons", [])) or "(no reasons shown)"
        print(f"     {who.role.value:18s} sees: {view['message']} {reasons}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="icp", description="Investment compliance platform on a synthetic firm")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="a short tour of the six products and the strategy")
    bench = sub.add_parser("bench", help="run the benchmarks and write reports/*.json")
    bench.add_argument(
        "names", nargs="*", help="pretrade, disclosure, surveillance, reporting, radar, pa, strategy (default: all)"
    )
    bench.add_argument("--check", action="store_true", help="fail if a fresh run differs from reports/")
    report = sub.add_parser("report", help="regenerate the README result tables from reports/")
    report.add_argument("--check", action="store_true", help="fail if a README table is out of date")
    rules = sub.add_parser("rules", help="rulebook tools")
    rules_sub = rules.add_subparsers(dest="rules_command", required=True)
    validate = rules_sub.add_parser("validate", help="validate a rulebook file")
    validate.add_argument("path", nargs="?", help="a rulebook TOML file (default: the built-in one)")
    serve = sub.add_parser("serve", help="run the HTTP API (needs the serve extra)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    token = sub.add_parser("token", help="issue a signed API token (needs ICP_AUTH_SECRET)")
    token.add_argument("--user", required=True)
    token.add_argument("--role", required=True, choices=[r.value for r in Role])
    token.add_argument("--minutes", type=int, default=60)
    args = parser.parse_args(argv)

    if args.command == "demo":
        try:
            demo()
        except BrokenPipeError:  # output piped into a command that stopped reading, such as `head`
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    if args.command == "bench":
        from icp.experiments import BENCHES
        from icp.experiments import bench as run_bench

        unknown = sorted(set(args.names) - set(BENCHES))
        if unknown:
            parser.error(f"unknown benchmark(s): {', '.join(unknown)}")
        problems = run_bench(args.names or None, check=args.check)
        for p in problems:
            print(p, file=sys.stderr)
        if not args.check:
            print(f"wrote reports/ for {', '.join(args.names or BENCHES)}")
        return 1 if problems else 0
    if args.command == "report":
        from icp.report import update

        stale = update(Path(), check=args.check)
        if args.check and stale:
            print("out of date (run `icp report`): " + ", ".join(stale), file=sys.stderr)
            return 1
        print("README tables are up to date" if args.check else f"updated {len(stale)} file(s)")
        return 0
    if args.command == "rules":
        from icp.firm.reference import FUNDS
        from icp.pretrade.rules import RuleBook, RuleError

        try:
            book = RuleBook.load(args.path)
            book.validate_funds({f.id for f in FUNDS})
        except (RuleError, OSError) as exc:
            print(f"invalid: {exc}", file=sys.stderr)
            return 1
        print(f"valid: {len(book)} rules")
        return 0
    from icp.api.auth import AuthConfigError, HeaderIdentity, identity_for, identity_from_env

    if args.command == "token":
        try:
            print(identity_from_env().issue(Principal(args.user, Role(args.role)), args.minutes))
        except (AuthConfigError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    try:
        identity = identity_for(args.host)
    except AuthConfigError as exc:
        print(exc, file=sys.stderr)
        return 1
    try:
        import uvicorn
    except ImportError:
        print("install the serve extra: pip install -e '.[serve]'", file=sys.stderr)
        return 1
    from icp.api.app import create_app

    if isinstance(identity, HeaderIdentity):
        print("Local mode: callers are believed when they send X-User and X-Role. Set ICP_AUTH_SECRET to need tokens.")
    uvicorn.run(create_app(identity=identity), host=args.host, port=args.port)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
