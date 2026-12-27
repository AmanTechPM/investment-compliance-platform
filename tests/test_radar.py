from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from urllib.parse import urlparse

import httpx
import pytest

from icp.ai.client import ChatClient, LLMConfig
from icp.disclosure.monitor import DisclosureMonitor
from icp.radar.corpus import APPLICABILITY, AS_OF, DOC_TYPES, STATUSES, load_items
from icp.radar.extract import (
    VARIANTS,
    Extraction,
    LLMExtractor,
    ReferenceExtractor,
    dates_of,
    ground,
    topics_of,
)
from icp.radar.inventory import REQUIREMENTS, regime_control_id
from icp.radar.triage import Radar, evaluate, register, remediate_ownership_limit, status_counts
from icp.surveillance.detectors import DEFAULTS

ITEMS = load_items()
BY_ID = {i.id: i for i in ITEMS}


@pytest.fixture(scope="module")
def radar() -> Radar:
    return Radar()


@pytest.fixture(scope="module")
def reference_run(radar):
    return radar.run(ITEMS, ReferenceExtractor())


def test_corpus_is_well_formed() -> None:
    assert len(ITEMS) == len(BY_ID) == 20
    for item in ITEMS:
        host = urlparse(item.url).hostname or ""
        assert item.url.startswith("https://") and item.published <= AS_OF
        assert host.endswith(".example") == item.synthetic, item.id
        e = item.expected
        assert e.doc_type in DOC_TYPES and e.applicable in APPLICABILITY and e.status in STATUSES
        assert e.thread in BY_ID and BY_ID[e.thread].published <= item.published


def test_inventory_matches_the_platform(scenario, radar) -> None:
    controls = radar.controls
    assert {f"rule:{r.id}" for r in scenario.rulebook} <= set(controls)
    assert {f"detector:{d}" for d in DEFAULTS} <= set(controls)
    monitor = DisclosureMonitor(scenario.ref, scenario.history, scenario.shares)
    assert {regime_control_id(r.name) for r, _ in monitor.regimes()} == {c for c in controls if c.startswith("regime:")}
    for item in ITEMS:
        assert set(item.expected.controls) <= set(controls), item.id
    assert {r.control for r in REQUIREMENTS} <= set(controls)
    assert controls["rule:EOF-UCITS-10"].covers_topic("EU", "ucits-diversification")
    assert controls["rule:GEF-ISSUER-10"].covers_topic("US", "fund-mandates")


def test_reference_pipeline_reproduces_the_signed_off_triage(reference_run) -> None:
    triaged, threads = reference_run
    result = evaluate(triaged, threads)
    assert result["wrong"] == {} and result["controls_precision"] == result["controls_recall"] == 1.0
    assert result["threads_recall"] == 1.0 and result["register_rows"] == 16 and result["open_past_date"] == 0
    assert status_counts(threads) == {
        "assessed": 2,
        "monitor": 1,
        "not applicable": 2,
        "open": 4,
        "ready": 4,
        "routed": 3,
    }


def test_threads_take_dates_from_the_latest_official_item(reference_run) -> None:
    rows = {r["thread"]: r for r in register(reference_run[1])}
    sho = rows["R02"]
    assert sho["items"] == ["R02", "R03", "R04"] and sho["date"] == "2028-01-02" and sho["date_kind"] == "compliance"
    assert sho["status"] == "open" and sho["owner"] == "Compliance technology (unassigned)"
    assert rows["R06"]["items"] == ["R06", "S05"] and rows["R06"]["title"].startswith("PS26/5")
    assert rows["R10"]["date"] == "2028-04-03" and rows["R10"]["days_remaining"] == (date(2028, 4, 3) - AS_OF).days
    assert rows["S03"]["status"] == "open" and "code change" in rows["S03"]["reason"]


def test_variants_show_what_each_part_is_for(radar) -> None:
    first_date, title_only = VARIANTS
    dates = evaluate(*radar.run(ITEMS, first_date))
    assert {"R03", "R04", "R11"} <= set(dates["wrong"]["compliance"]) and dates["compliance_correct"] < 20
    titles = evaluate(*radar.run(ITEMS, title_only))
    assert titles["controls_recall"] < 1.0 and titles["controls_precision"] == 1.0
    flat = evaluate(*radar.run(ITEMS, ReferenceExtractor(), threading=False))
    assert flat["threads_recall"] == 0.0 and flat["register_rows"] == 20 and flat["open_past_date"] == 2


def test_date_cues() -> None:
    assert dates_of(
        "The exemption from compliance lasts until 2 January 2028. Filings will be due by 14 February 2028."
    ) == (
        None,
        date(2028, 1, 2),
    )
    assert dates_of("From 13 July 2026, new rules apply. A second phase follows on 30 November 2026.") == (
        date(2026, 7, 13),
        None,
    )
    assert dates_of("It takes effect on 2 January 2024 and compliance is required from 2 January 2025.") == (
        date(2024, 1, 2),
        date(2025, 1, 2),
    )
    assert topics_of("Form SHO and Schedule 13G") == ("beneficial-ownership", "short-position-reporting")


def test_screening_edge_cases(radar) -> None:
    unknown = Extraction("final rule", None, None, "", ("short-selling",))
    assert radar.screen(unknown)[0] == "review"
    assert radar.screen(replace(unknown, jurisdiction="US", topics=()))[0] == "review"
    assert radar.screen(replace(unknown, jurisdiction="UK", topics=("13f",)))[0] == "not applicable"
    assert radar.screen(replace(unknown, doc_type="speech"))[0] == "monitor"


def test_requirement_tests_exercise_the_code(radar, reference_run) -> None:
    results = {(r.thread, r.control): r.check(radar.platform) for r in REQUIREMENTS}
    assert results[("R01", "regime:us-13g")][0] and "16 Nov 2026" in results[("R01", "regime:us-13g")][1]
    assert results[("R06", "regime:uk-ssr")][0] and not results[("S01", "rule:FIRM-OWN-14.9")][0]
    assert not results[("R10", "report:uk-transactions")][0] and not results[("S03", "detector:front_running")][0]
    longer = {
        **radar.platform.surveillance,
        "front_running": {**DEFAULTS["front_running"], "lookback_trading_days": 1.0},
    }
    fixed = Radar(replace(radar.platform, surveillance=longer))
    assert {th.id: th.status for th in fixed.run(ITEMS, ReferenceExtractor())[1]}["S03"] == "ready"
    extra = Radar(replace(radar.platform, surveillance={**longer, "layering": {"min_layers": 3.0}}))
    r08 = {th.id: th for th in extra.run(ITEMS, ReferenceExtractor())[1]}["R08"]
    assert r08.status == "open" and "not layering" in r08.reason
    untested = Radar(requirements=())
    assert {th.id: th.reason for th in untested.run(ITEMS, ReferenceExtractor())[1]}[
        "R09"
    ] == "no requirement test written yet"


def test_closing_an_item_through_maker_checker(radar) -> None:
    result = remediate_ownership_limit(radar, ITEMS, ReferenceExtractor())
    assert result["before"]["status"] == "open" and result["after"]["status"] == "ready"
    assert result["approval"]["maker"] != result["approval"]["checker"]
    assert "12.0%" in result["after"]["evidence"][0]
    assert {th.id: th.status for th in radar.run(ITEMS, ReferenceExtractor())[1]}["S01"] == "open"  # unchanged


def model(replies: list) -> ChatClient:
    queue = list(replies)

    def handler(request: httpx.Request) -> httpx.Response:
        reply = queue.pop(0)
        if reply == "error":
            return httpx.Response(500)
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    return ChatClient(LLMConfig("https://llm.example/v1", "mock"), transport=httpx.MockTransport(handler))


def test_model_answers_are_grounded_before_use(radar) -> None:
    r04 = BY_ID["R04"]
    good = {"doc_type": "exemptive relief", "effective": None, "compliance": "2028-01-02", "jurisdiction": "US",
            "topics": ["short-position-reporting"]}  # fmt: skip
    invented = {
        **good,
        "compliance": "2027-06-30",
        "topics": ["short-position-reporting", "crypto"],
        "doc_type": "memo",
    }
    extractor = LLMExtractor(model([good, invented, "error", {**good, "effective": "soon", "jurisdiction": "Mars"}]))
    assert extractor.name == "model: mock" and "short-position-reporting" in extractor.system
    ok = extractor.extract(r04)
    assert ok.flags == () and ok.compliance == date(2028, 1, 2) and ok.topics == ("short-position-reporting",)
    bad = extractor.extract(r04)
    assert bad.compliance is None and bad.doc_type == "unknown" and bad.topics == ("short-position-reporting",)
    assert any("does not appear in the text" in f for f in bad.flags) and any("crypto" in f for f in bad.flags)
    failed = extractor.extract(r04)
    assert failed.flags and failed.flags[0].startswith("model error")
    odd = extractor.extract(r04)
    assert odd.effective is None and odd.jurisdiction == "" and len(odd.flags) == 2
    assert ground(r04, {"doc_type": "final rule", "topics": "13f"}).topics == ()


def test_flagged_items_go_to_a_person(radar) -> None:
    items = [BY_ID["R09"]]
    invented = {"doc_type": "final rule", "effective": "2023-02-01", "compliance": None, "jurisdiction": "US",
                "topics": ["13f"]}  # fmt: skip
    _, threads = radar.run(items, LLMExtractor(model([invented])))
    assert threads[0].status == "review" and "does not appear in the text" in threads[0].reason
