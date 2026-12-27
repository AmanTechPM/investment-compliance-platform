"""Render the result tables in the README files from ``reports/*.json``.

Each generated block sits between ``<!-- BEGIN name -->`` and ``<!-- END name -->``. ``icp report`` rewrites the
blocks; ``icp report --check`` fails if any block is out of date, so a number in a README always comes from a report.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

Reports = dict[str, dict[str, Any]]
FILES = (
    "README.md",
    "products/01-pre-trade-compliance/README.md",
    "products/02-disclosure-monitor/README.md",
    "products/03-trade-surveillance/README.md",
    "products/04-regulatory-reporting/README.md",
    "products/05-regulatory-change-radar/README.md",
    "products/06-personal-trading/README.md",
    "products/07-strategy/README.md",
    "products/07-strategy/strategy-memo.md",
)
NAMES = ("pretrade", "disclosure", "surveillance", "reporting", "radar", "pa", "strategy")
_BLOCK = re.compile(r"(<!-- BEGIN (?P<name>[\w-]+) -->\n)(?P<body>.*?)(<!-- END (?P=name) -->)", re.DOTALL)


def load(root: Path = Path()) -> Reports:
    return {name: json.loads((root / "reports" / f"{name}.json").read_text(encoding="utf-8")) for name in NAMES}


def table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(v: Any) -> str:
        return str(v).replace("|", "\\|")

    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(" --- " for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def _n(v: float) -> str:
    return f"{v:,.0f}"


def _num(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:g}"


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v:g}%"


MEANING = {
    "new control": "A check the legacy engine did not have stopped or flagged the order",
    "intended change": "Counting today's open orders, as designed",
    "data difference": "The reconciled shares-outstanding figure instead of one vendor's",
    "legacy defect": "The legacy engine got it wrong (rounding)",
    "combination": "Two documented differences together",
    "unexplained": "No documented difference explains it: investigate before cutover",
}


def scenario(r: Reports) -> str:
    s = r["pretrade"]["scenario"]
    return (
        f"Synthetic firm, seed {s['seed']}: {s['issuers']} issuers, {s['instruments']} instruments, {s['funds']} funds, "
        f"{s['rules']} rules, and {_n(s['orders'])} orders over {s['trading_days']} trading days ({s['period']})."
    )


def shadow_summary(r: Reports) -> str:
    sh = r["pretrade"]["shadow"]
    rows = [[c, n, MEANING[c]] for c, n in sh["by_category"].items()]
    intro = (
        f"The legacy engine's {_n(sh['orders'])} recorded decisions were replayed with {sh['replay_mismatches']} "
        f"mismatches, and the new engine disagreed on {sh['disagreements']} orders: {sh['filled_but_new_blocks']} "
        f"orders that traded would have been stopped, {sh['blocked_but_new_passes']} that were stopped would have "
        f"passed, and {sh['new_warnings']} would have carried a new warning."
    )
    return intro + "\n\n" + table(["Disagreement", "Orders", "What it means"], rows)


def planted_orders(r: Reports) -> str:
    rows = [
        [
            p["order"],
            p["date"],
            p["fund"],
            p["legacy"],
            p["new"],
            p["category"] + (f" ({', '.join(p['explained_by'])})" if p["explained_by"] else ""),
        ]
        for p in r["pretrade"]["planted_orders"]
    ]
    return table(["Planted order", "Date", "Fund", "Legacy", "New", "Explained as"], rows)


def rollout(r: Reports) -> str:
    rows = [
        [desk, _n(v["orders"]), v["disagreements"], v["unexplained"], v["before_root_cause"], v["after_root_cause"]]
        for desk, v in r["pretrade"]["rollout"].items()
    ]
    return table(
        [
            "Desk",
            "Orders seen in shadow",
            "Disagreements",
            "Unexplained",
            "Eligible stage",
            "After the cause is documented",
        ],
        rows,
    )


def controls(r: Reports) -> str:
    rows = []
    for p in r["pretrade"]["controls"]["preventive"]:
        gaps = ", ".join(f"{k} {v:,}" for k, v in p["gaps_by_asset_class"].items()) or "none"
        rows.append([p["engine"], _n(p["probes"]), _n(p["stopped"]), f"{p['gaps']:,} ({gaps})"])
    fills = r["pretrade"]["controls"]["detective_fills_in_restricted_issuers"]
    tail = (
        f"\n\nThe detective test found {len(fills)} fills in restricted issuers in the legacy history, all through "
        f"instruments other than the equity: {', '.join(sorted({f['asset_class'] for f in fills}))}."
    )
    return table(["Engine", "Probe orders", "Stopped by the restricted-list rule", "Gaps"], rows) + tail


def backtests(r: Reports) -> str:
    parts = []
    for b in r["pretrade"]["backtests"]:
        money = "USD" in b["change"]
        rows = [
            [
                f"{_n(row['value'])}" if money else f"{row['value']:g}%",
                _n(row["orders_checked"]),
                row["orders_changed"],
                row["of_which_filled"],
                _n(row["notional_usd_affected"]),
            ]
            for row in b["rows"]
        ]
        parts.append(
            f"**{b['change']}** (`{b['rule']}`)\n\n"
            + table(
                ["Limit", "Orders checked", "Orders that would change", "Of which traded", "Notional affected (USD)"],
                rows,
            )
        )
    return "\n\n".join(parts)


def drafting(r: Reports) -> str:
    d = r["pretrade"]["drafting"]
    rows = [
        [
            row["drafter"] + (" (harmless difference)" if row.get("harmless_difference") else ""),
            f"{row['correct']}/{row['clauses']}",
            _pct(row["exact_match_pct"]),
            ", ".join(row["failed_clauses"]) or "none",
        ]
        for row in d["drafters"]
    ]
    if model := d["model"]:
        rows.append(
            [
                "live model",
                f"{model['correct']}/{model['clauses']}",
                _pct(model["exact_match_pct"]),
                ", ".join(model["failed_clauses"]) or "none",
            ]
        )
    return (
        f"{d['clauses']} clauses: {d['checkable']} can be checked before a trade, "
        f"{d['clauses'] - d['checkable']} cannot and must be declined.\n\n"
        + table(["Drafter", "Correct by behaviour", "Field-by-field match", "Clauses it got wrong"], rows)
    )


def latency(r: Reports) -> str:
    lat, env = r["pretrade"]["shadow"]["latency_ms"], r["pretrade"]["environment"]
    return (
        table(["p50", "p95", "p99", "max"], [[f"{lat[k]:.3f} ms" for k in ("p50", "p95", "p99", "max")]])
        + f"\n\nMeasured over every order in the replay, single-threaded, Python {env['python']} on {env['cpus']} CPUs. "
        "These are timings of this reference implementation on one machine, not a production latency claim."
    )


HIGHLIGHT = ("US05", "US29", "US33", "US17", "US23", "UK02", "EU03", "IN04", "IN07", "SWH")


def obligations(r: Reports, full: bool = False) -> str:
    rows = [
        [
            o["event_date"],
            o["regime"],
            o["kind"],
            o["issuer"],
            f"{o['pct']:,.0f} contracts" if o["regime"] == "Position limits" else f"{o['pct']:.2f}%",
            "" if o["kind"] == "breach resolved" else o["deadline"],
            o["cause"],
        ]
        for o in r["disclosure"]["obligations"]["rows"]
        if full or o["issuer"] in HIGHLIGHT
    ]
    counts = ", ".join(f"{k} {v}" for k, v in r["disclosure"]["obligations"]["by_regime"].items())
    head = f"{r['disclosure']['obligations']['total']} obligations ({counts})."
    return head + "\n\n" + table(["Date", "Regime", "Obligation", "Issuer", "Holding", "Deadline", "Cause"], rows)


def vendors(r: Reports) -> str:
    names = {
        "vendor_a": "Vendor A only",
        "vendor_b": "Vendor B only",
        "reconciled": "Lower of the two",
        "dual": "Both, disagreements to a person",
    }
    rows = [
        [
            names[v["source"]],
            "yes" if v["corporate_action_calendar"] else "no",
            v["missed"],
            v["false"],
            v["for_review"],
        ]
        for v in r["disclosure"]["vendors"]
    ]
    return table(
        [
            "Shares outstanding from",
            "Corporate-actions calendar",
            "Missed obligations",
            "False obligations",
            "Sent for review",
        ],
        rows,
    )


def surveillance_dataset(r: Reports) -> str:
    d = r["surveillance"]["dataset"]
    return (
        f"{d['days']} trading days, {d['instruments']} US equities: {_n(d['order_events'])} order events, "
        f"{_n(d['executions'])} executions, {_n(d['market_data_bars'])} one-minute bars and "
        f"{d['personal_account_trades']} personal-account trades, with {d['planted_cases']} planted cases "
        f"({', '.join(f'{k} {v}' for k, v in d['planted_by_pattern'].items())}), of which "
        f"{len(d['planted_subtle'])} sit close to the default thresholds."
    )


def scorecard(r: Reports) -> str:
    sc = r["surveillance"]["defaults"]["scorecard"]
    rows = [
        [
            d,
            v["alerts"],
            v["true_alerts"],
            f"{len(v['caught'])}/{v['cases']}",
            ", ".join(v["missed"]) or "none",
            _pct(v["precision_pct"]),
        ]
        for d, v in sc.items()
        if d != "all"
    ]
    a = sc["all"]
    rows.append(["**all**", a["alerts"], a["true_alerts"], f"{a['caught']}/{a['cases']}", "", ""])
    return table(["Detector", "Alerts", "Alerts on a planted case", "Planted caught", "Missed", "Precision"], rows)


def sweeps(r: Reports) -> str:
    parts = []
    for detector, rows in r["surveillance"]["sweeps"].items():
        values = " · ".join(
            f"{row['threshold']:g}: {row['alerts']} alerts, {row['caught']}/{row['cases']}" for row in rows
        )
        parts.append(f"- **{detector}**: {values}")
    return "\n".join(parts)


def below_line(r: Reports) -> str:
    rows = [
        [d, f"{v['threshold']:g}", v["candidates"], ", ".join(v["planted_cases"]) or "none"]
        for d, v in r["surveillance"]["below_the_line"].items()
    ]
    return table(["Detector", "Threshold", "Candidates within 20% below the line", "Planted cases among them"], rows)


def tuning(r: Reports) -> str:
    defaults = {
        d: v[k]
        for d, v in r["surveillance"]["defaults"]["calibration"].items()
        for k in v
        if k
        in {
            "min_size_ratio",
            "min_round_trips",
            "min_participation_pct",
            "max_minutes_ahead",
            "min_notional_usd",
            "min_deviation_bps",
        }
    }
    rows = []
    for t in r["surveillance"]["tuning"]:
        changed = ", ".join(
            f"{d} {_num(defaults[d])} → {_num(v)}" for d, v in t["thresholds"].items() if v != defaults[d]
        )
        rows.append(
            [
                t["capacity"],
                t["alerts"],
                f"{t['caught']}/{t['cases']}",
                changed or "defaults",
                ", ".join(t["missed"]) or "none",
            ]
        )
    return table(
        ["Alert budget (month)", "Alerts", "Planted caught", "Thresholds changed from the defaults", "Missed"], rows
    )


def outages(r: Reports) -> str:
    rows = [
        [
            o["outage"],
            ", ".join(o["cases_lost"]) or "none",
            "yes" if o["completeness_flagged"] else "**no**",
            o["gaps"][0]["detail"] if o["gaps"] else "",
        ]
        for o in r["surveillance"]["outages"]
    ]
    return table(["Outage", "Planted cases lost", "Completeness check flagged it", "First exception"], rows)


def summaries_table(r: Reports) -> str:
    s = r["surveillance"]["summaries"]
    rows = [
        [
            w["writer"],
            _pct(w["all_checks_pass_pct"]),
            _pct(w["numbers_supported_pct"]),
            _pct(w["key_facts_present_pct"]),
            _pct(w["no_conclusion_pct"]),
        ]
        for w in s["writers"]
    ]
    if model := s["model"]:
        rows.append(
            [
                model["writer"],
                _pct(model["all_checks_pass_pct"]),
                _pct(model["numbers_supported_pct"]),
                _pct(model["key_facts_present_pct"]),
                _pct(model["no_conclusion_pct"]),
            ]
        )
    n = s["writers"][0]["summaries"]
    return f"Each writer summarised the same {n} alerts.\n\n" + table(
        ["Writer", "All checks pass", "Numbers supported", "Key facts present", "No conclusion drawn"], rows
    )


# ---------------------------------------------------------------------------------------------- project 4
def reporting_summary(r: Reports) -> str:
    s, t = r["reporting"]["scope"], r["reporting"]["transactions"]
    rejected = ", ".join(f"{n} for {rule}" for rule, n in t["rejections"].items()) or "nothing"
    held = ", ".join(f"{n} for {rule}" for rule, n in t["held_by_own_validation"].items()) or "nothing"
    return (
        f"{s['reporting_entity']} (synthetic) had {_n(t['executions_in_scope'])} reportable executions in UK and EU "
        f"shares for funds {', '.join(s['funds'])} over {s['trading_days']} trading days ({s['period']}). As the "
        f"quarter ran, the pipeline produced {_n(t['reports_produced'])} reports and the gateway accepted "
        f"{_n(t['reports_accepted'])} in the end. The gateway rejected {rejected}; the firm's own validation held "
        f"{held}. {_n(t['late'])} executions were reported late and {_n(t['never_reported'])} were never reported."
    )


def reporting_defects(r: Reports) -> str:
    rep = r["reporting"]
    existing = set(rep["controls"]["existing"])
    rows = []
    for d in rep["defects"]:
        found = sorted(d["detected_by"].items(), key=lambda kv: (kv[1], kv[0]))
        days = d["days_to_detect"]
        when = "never" if days is None else f"{days} (before it began)" if days < 0 else str(days)
        period = d["start"] if d["start"] == d["end"] else f"{d['start']} to {d['end']}"
        rows.append(
            [
                d["defect"],
                d["title"],
                period,
                _n(d["reports_affected"]),
                ", ".join(f"{c} {day}" for c, day in found) or "none",
                when,
                "yes" if d["found_by_existing_controls"] else "no",
            ]
        )
    s = rep["summary"]
    legend = " · ".join(
        f"**{c}** {name}{' (existing)' if c in existing else ''}" for c, name in rep["controls"]["names"].items()
    )
    return (
        f"The two controls the firm had found {s['found_by_existing_controls']} of the {s['defects']} planted defects; "
        f"with the factory's five added, {s['found_by_any_control']} of {s['defects']} were found.\n\n"
        + table(
            [
                "Defect",
                "What went wrong",
                "Period",
                "Executions affected",
                "Found by (first date)",
                "Days to first detection",
                "Existing controls found it",
            ],
            rows,
        )
        + "\n\n"
        + legend
    )


def reporting_remediation(r: Reports) -> str:
    rows = [
        [x["defect"], _n(x["cancels"]), _n(x["new_reports"]), "yes" if x["notify_regulator"] else "no", x["reason"]]
        for x in r["reporting"]["remediation"]
    ]
    return (
        table(["Defect", "Cancellations", "New reports", "Errors and omissions notification", "What it covers"], rows)
        + "\n\nThe draft notice for D4, which a compliance officer reviews before anything is sent:\n\n```text\n"
        + r["reporting"]["notification_draft"]
        + "\n```"
    )


def thirteenf_block(r: Reports) -> str:
    f = r["reporting"]["thirteenf"]
    peak = max(f["filing_test"]["month_end_values_usd"].values())
    rows = [[d["defect"], d["title"], d["lines_affected"], ", ".join(d["detected_by"]) or "none"] for d in f["defects"]]
    k = f["findings"]
    return (
        f"Quarter ended {f['quarter_end']}, due {f['due']}. The adviser must file: its 13(f) securities reached "
        f"${peak / 1e9:,.2f}bn at a month-end, against the ${f['filing_test']['threshold_usd'] / 1e6:,.0f}m threshold. "
        f"The book of record gives {f['lines_book']} lines worth ${_n(f['value_book_usd'])}; the production job "
        f"produced {f['lines_as_run']} lines worth ${_n(f['value_as_run_usd'])}, {f['value_gap_pct']}% less. Schema "
        f"validation (K1) raised {k['K1']} findings, reconciliation with the book (K2) {k['K2']}, and the price "
        f"reasonableness check (K3) {k['K3']}.\n\n"
        + table(["Defect", "What went wrong", "Lines affected", "Found by"], rows)
    )


# ---------------------------------------------------------------------------------------------- project 5
def _radar_row(p: dict[str, Any]) -> list[Any]:
    n = p["items"]
    return [
        p["pipeline"],
        f"{p['doc_type_correct']}/{n}",
        f"{p['effective_correct']}/{n}",
        f"{p['compliance_correct']}/{n}",
        f"{p['applicable_correct']}/{n}",
        f"{p['controls_precision']:.2f} / {p['controls_recall']:.2f}",
        f"{p['threads_precision']:.2f} / {p['threads_recall']:.2f}",
        f"{p['status_correct']}/{n}",
        p["register_rows"],
        p["open_past_date"],
    ]


def radar_pipelines(r: Reports) -> str:
    rd = r["radar"]
    rows = [_radar_row(p) for p in rd["pipelines"]]
    if rd["model"]:
        rows.append(_radar_row(rd["model"]))
    c = rd["corpus"]
    text = (
        f"{c['items']} items ({c['real']} real publications summarised in our own words, {c['synthetic']} synthetic), "
        f"triaged as of {rd['as_of']} against {rd['inventory']['controls']} controls and "
        f"{rd['inventory']['requirement_tests']} requirement tests.\n\n"
    )
    text += table(
        [
            "Pipeline",
            "Document type",
            "Effective date",
            "Compliance date",
            "Applies to the firm",
            "Controls (precision / recall)",
            "Threads (precision / recall)",
            "Status",
            "Register rows",
            "Open items already past their date",
        ],
        rows,
    )
    return text


def radar_register(r: Reports) -> str:
    rows = []
    closed = ("not applicable", "monitor", "routed")
    for row in r["radar"]["register"]:
        days = row["days_remaining"]
        left = "" if days is None or row["status"] in closed else "in force" if days < 0 else f"{days} days"
        when = f"{row['date_kind']} {row['date']}" if row["date"] else ""
        why = (
            "; ".join(t["evidence"] for t in row["tests"]) if row["status"] in ("ready", "assessed") else row["reason"]
        )
        rows.append(
            [
                ", ".join(row["items"]),
                f"[{row['title']}]({row['url']})",
                row["status"],
                when,
                left,
                row["owner"],
                why,
            ]
        )
    counts = ", ".join(f"{n} {status}" for status, n in r["radar"]["status_counts"].items())
    return f"{counts}.\n\n" + table(["Items", "Change", "Status", "Date", "Time left", "Owner", "Evidence"], rows)


def radar_remediation(r: Reports) -> str:
    x = r["radar"]["remediation"]
    a = x["approval"]
    return (
        f"Item {x['item']} was {x['before']['status']}: {x['before']['evidence'][0]}. A compliance analyst proposed "
        f"{x['change']} and a compliance officer approved it ({a['request']}: maker {a['maker']}, checker "
        f"{a['checker']}). The requirement test, run again on the changed rulebook, now reads "
        f'"{x["after"]["evidence"][0]}", and the item is {x["after"]["status"]}.'
    )


# ---------------------------------------------------------------------------------------------- project 6
def pa_summary(r: Reports) -> str:
    d, m = r["pa"]["default_policy"], r["pa"]["month"]
    o = d["outcomes"]
    return (
        f"{m['employees']} employees, {m['broker_feed_trades']} trades in their brokers' feeds and {d['requests']} "
        f'pre-clearance requests ({m["period"]}), replayed under the policy "{d["policy"]}". {o.get("approved", 0)} '
        f"requests were approved, {o.get('denied', 0)} denied and {o.get('exempt', 0)} exempt, so {d['prevented']} of "
        f"the trades would not have happened. Post-trade review of the broker feeds found {d['breaks']} breaks, "
        f"{d['breaks_on_unplanted_trades']} of them on trades with no planted breach. {d['look_forward_reviews']} "
        f"trades were followed within seven days by a fund trading the same issuer and go to a look-forward review. "
        f"{d['generic_denials']} of the denials carry the same generic message, so a refusal reveals nothing about "
        f"the firm's lists or orders."
    )


def pa_planted(r: Reports) -> str:
    d = r["pa"]["default_policy"]
    rows = [
        [p["id"], p["kind"], p["description"], p["expected"], "; ".join(p["caught_by"]) or "not caught"]
        for p in d["planted"]
    ]
    return f"{d['planted_caught']} of {len(rows)} planted breaches caught.\n\n" + table(
        ["Planted", "Kind", "What happened", "Layer that should catch it", "Caught by"], rows
    )


def pa_policies(r: Reports) -> str:
    rows = [
        [
            p["policy"],
            f"{p['approved_pct']:g}%",
            ", ".join(p["cases_prevented"]) or "none",
            " · ".join(f"{desk} {pct:g}%" for desk, pct in p["approval_by_desk_pct"].items()),
        ]
        for p in r["pa"]["policies"]
    ]
    n = r["pa"]["policies"][0]["requests"]
    return f"Each policy decided the same {n} requests made before trades in the brokers' feeds.\n\n" + table(
        ["Policy", "Requests approved", "Planted cases prevented (of FR-1, FR-2, FR-3, TA-2)", "Approved, by desk"],
        rows,
    )


def pa_views(r: Reports) -> str:
    v = r["pa"]["views"]
    emp, comp = v["employee"], v["compliance"]
    reasons = "; ".join(f"{x['rule']}: {x['detail']}" for x in comp.get("reasons", []))
    return f"The request behind planted case {v['planted_case']}, as each side sees it:\n\n" + table(
        ["Who", "Outcome", "Message", "Reasons shown"],
        [
            ["The employee who asked", emp["outcome"], emp["message"], "none"],
            ["A compliance analyst", comp["outcome"], comp["message"], reasons],
        ],
    )


# ---------------------------------------------------------------------------------------------- project 7
AREAS = {"pretrade": 1, "disclosure": 2, "surveillance": 3, "reporting": 4, "radar": 5, "pa": 6}


def _label(d: dict[str, Any], option_id: str | None) -> str:
    return next((o["label"] for o in d["options"] if o["id"] == option_id), "none")


def _short(d: dict[str, Any], option_id: str) -> str:
    return next(o["short"] for o in d["options"] if o["id"] == option_id)


def _factor(value: Any) -> str:
    if value is None:
        return "no eligible alternative"
    return f"{value}" if isinstance(value, str) else f"{value:.2f}×"


def strategy_decisions(r: Reports) -> str:
    rows = []
    for d in r["strategy"]["decisions"]:
        wins = d["wins_share"]
        rows.append(
            [
                f"{d['product']}. {d['title']}",
                _label(d, d["recommended"]),
                _label(d, d["runner_up"]) if d["runner_up"] else "none eligible",
                " · ".join(f"{_short(d, k)} {v:.0%}" for k, v in sorted(wins.items(), key=lambda kv: -kv[1])),
                _factor(d["break_even_cost_factor"]),
            ]
        )
    return table(
        ["Area", "Recommended", "Runner-up", "Wins across weight draws", "Recommended still wins up to this cost"],
        rows,
    )


def strategy_scorecard(r: Reports) -> str:
    rows = []
    for d in r["strategy"]["decisions"]:
        for o in d["options"]:
            rows.append(
                [
                    f"{d['product']}. {d['title']}",
                    o["label"],
                    o["evidence"],
                    "yes" if o["meets_standard"] else "**no**",
                    f"{o['cost_5y']:.1f}",
                    o["months"],
                    o["change_days"],
                    o["coverage"],
                    f"{o['total']:.3f}" + (" ✓" if o["id"] == d["recommended"] else ""),
                ]
            )
    standards = "\n".join(f"- **{d['title']}**: {d['standard']}." for d in r["strategy"]["decisions"])
    return (
        "Control standards (an option that misses its standard is not eligible, whatever it costs):\n\n"
        + standards
        + "\n\n"
        + table(
            [
                "Area",
                "Option",
                "Measured evidence",
                "Meets the standard",
                "5-year cost (engineer-years)",
                "Months to live",
                "Days to make a change",
                "Coverage (1-5)",
                "Score",
            ],
            rows,
        )
    )


def strategy_portfolio(r: Reports) -> str:
    rows = [
        [p["portfolio"], f"{p['cost_5y']:.1f}", f"{p['standards_met']} of {p['decisions']}", ", ".join(p["choices"])]
        for p in r["strategy"]["portfolio"]
    ]
    return table(["Portfolio", "5-year cost (engineer-years)", "Control standards met", "Choices"], rows)


def strategy_weights(r: Reports) -> str:
    measured = {"effectiveness"}
    rows = [
        [c, f"{w:.0%}", "measured by the products' benchmarks" if c in measured else "assumption in strategy.toml"]
        for c, w in r["strategy"]["inputs"]["weights"].items()
    ]
    return table(["Criterion", "Weight", "Source"], rows)


def strategy_roadmap(r: Reports) -> str:
    rm = r["strategy"]["roadmap"]
    rows = [
        [
            s["engineers"],
            f"{s['dated_items_on_time']} of {s['dated_items']}",
            ", ".join(f"{x['id']} (due {x['due']}, done {x['finish']})" for x in s["late"]) or "none",
            s["backlog_done"] or "not within ten years",
            "yes" if s["done_by_target"] else "no",
        ]
        for s in rm["scenarios"]
    ]
    hopeless = "; ".join(
        f"{x['id']} {x['title']} (due {x['due']}, earliest possible finish {x['earliest_finish']})"
        for x in rm["too_late_for_any_team"]
    )
    text = table(
        [
            "Engineers on change work",
            "Dated items on time",
            "Late (and could have been on time)",
            "Backlog done",
            f"Done by {rm['target']}",
        ],
        rows,
    )
    if hopeless:
        text += (
            f"\n\nToo late for any team, starting {rm['start']}: {hopeless}. It needs a new date or an interim control."
        )
    smallest = rm["smallest_team_meeting_dates_and_target"]
    if smallest is not None:
        text += (
            f"\n\nThe smallest team that meets every date that can still be met and finishes by {rm['target']}: "
            f"**{smallest} engineers** (only dates were the test: {rm['smallest_team_meeting_dates']})."
        )
    return text


def strategy_plan(r: Reports) -> str:
    rm = r["strategy"]["roadmap"]
    rows = []
    for p in rm["plan"]:
        status = "too late for any team" if p["too_late_for_any_team"] else "late" if p["late"] else ""
        rows.append(
            [
                p["id"],
                p["title"],
                p["product"],
                p["radar"] or "",
                p["effort"],
                p["due"] or "",
                p["start"],
                p["finish"],
                status,
            ]
        )
    return f"With {rm['plan_for']} engineers:\n\n" + table(
        ["Item", "Work", "Product", "Radar item", "Engineer-weeks", "Due", "Starts", "Done", ""], rows
    )


RENDERERS: dict[str, Callable[[Reports], str]] = {
    "scenario": scenario,
    "shadow-summary": shadow_summary,
    "planted-orders": planted_orders,
    "rollout": rollout,
    "controls": controls,
    "backtests": backtests,
    "drafting": drafting,
    "latency": latency,
    "obligations": obligations,
    "obligations-full": lambda r: obligations(r, full=True),
    "vendors": vendors,
    "surveillance-dataset": surveillance_dataset,
    "scorecard": scorecard,
    "sweeps": sweeps,
    "below-the-line": below_line,
    "tuning": tuning,
    "outages": outages,
    "summaries": summaries_table,
    "reporting-summary": reporting_summary,
    "reporting-defects": reporting_defects,
    "reporting-remediation": reporting_remediation,
    "thirteenf": thirteenf_block,
    "radar-pipelines": radar_pipelines,
    "radar-register": radar_register,
    "radar-remediation": radar_remediation,
    "pa-summary": pa_summary,
    "pa-planted": pa_planted,
    "pa-policies": pa_policies,
    "pa-views": pa_views,
    "strategy-decisions": strategy_decisions,
    "strategy-scorecard": strategy_scorecard,
    "strategy-portfolio": strategy_portfolio,
    "strategy-weights": strategy_weights,
    "strategy-roadmap": strategy_roadmap,
    "strategy-plan": strategy_plan,
}


def render(text: str, reports: Reports) -> str:
    def replace(m: re.Match[str]) -> str:
        name = m.group("name")
        if name not in RENDERERS:
            raise KeyError(f"no renderer for block {name!r}")
        return f"{m.group(1)}{RENDERERS[name](reports)}\n{m.group(4)}"

    return _BLOCK.sub(replace, text)


def update(root: Path = Path(), check: bool = False) -> list[str]:
    """Rewrite the generated blocks; with ``check``, list the files whose blocks are out of date instead."""
    reports = load(root)
    stale = []
    for name in FILES:
        path = root / name
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        new = render(text, reports)
        if new != text:
            stale.append(name)
            if not check:
                path.write_text(new, encoding="utf-8", newline="\n")
    return stale
