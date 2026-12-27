from __future__ import annotations

from dataclasses import replace
from datetime import date

import pytest

from icp.core.calendars import UK_MARKET
from icp.firm.model import Side
from icp.reporting import factory, thirteenf
from icp.reporting.identifiers import (
    LAPSE,
    REPORTING_ENTITY,
    InstrumentReference,
    instrument_reference,
    is_valid_lei,
    lei_registry,
    make_lei,
)
from icp.reporting.transactions import (
    DEFECTS,
    SCOPE_GAP_ISSUERS,
    Gateway,
    Sources,
    as_run,
    deadline,
    expected,
    scheduled_submission,
    validate,
)


@pytest.fixture(scope="module")
def sources(scenario) -> Sources:
    return Sources(scenario, lei_registry(scenario.ref), instrument_reference(scenario.ref))


@pytest.fixture(scope="module")
def quarter(scenario) -> factory.QuarterRun:
    return factory.run_quarter(scenario)


@pytest.fixture(scope="module")
def results(quarter) -> dict:
    return factory.evaluate(quarter)


def test_leis_carry_iso_7064_check_digits() -> None:
    lei = make_lei("EXCAPUKLLP")
    assert len(lei) == 20 and lei.startswith("ZZZZ") and is_valid_lei(lei)
    broken = lei[:-1] + ("0" if lei[-1] != "0" else "1")
    assert not is_valid_lei(broken) and not is_valid_lei(lei.lower()) and not is_valid_lei(lei[:-1])


def test_lei_registry_knows_the_lapse_and_the_renewal_watch(scenario) -> None:
    reg = lei_registry(scenario.ref)
    lei = reg.by_name[REPORTING_ENTITY]
    assert reg.status_on(lei, LAPSE[0]) == "LAPSED" and reg.status_on(lei, LAPSE[1]) == "LAPSED"
    assert reg.status_on(lei, date(2026, 9, 13)) == reg.status_on(lei, date(2026, 9, 18)) == "ISSUED"
    assert reg.status_on("ZZZZ00NOTREGISTERED0", LAPSE[0]) == "UNKNOWN"
    assert [r.name for r in reg.expiring(date(2026, 8, 17))] == [REPORTING_ENTITY]
    assert reg.expiring(date(2026, 8, 14)) == []


def test_instrument_scope_covers_uk_and_eu_shares_only(scenario) -> None:
    ref = instrument_reference(scenario.ref)
    uk = scenario.ref.equity_of("UK01").id
    eu_dual, eu_only = scenario.ref.equity_of("EU02").id, scenario.ref.equity_of("EU03").id
    us = scenario.ref.equity_of("US01").id
    assert ref.venues[uk] == {"UK"} and ref.venues[eu_dual] == {"EU", "UK"} and ref.venues[eu_only] == {"EU"}
    assert ref.reportable(eu_only, date(2026, 8, 3)) and not ref.reportable(us, date(2026, 8, 3))
    assert not InstrumentReference({uk: frozenset({"UK"})}, listed_from=date(2027, 1, 1)).reportable(
        uk, date(2026, 8, 3)
    )


def test_expected_report_follows_the_rules(sources) -> None:
    fills = sources.fills()
    short = next(o for o in fills if o.side is Side.SHORT and expected(sources, o) is not None)
    report = expected(sources, short)
    assert report is not None and report.capacity == "AOTC" and report.short_selling == "SESH"
    assert report.seller == sources.leis.by_name[sources.ref.funds[short.fund_id].legal_entity]
    assert report.trn == f"{short.id}-{short.trade_date:%Y%m%d}" and report.trading_time.endswith("Z")
    assert validate(report) == [] and report.as_dict()["trade_date"] == short.trade_date.isoformat()
    buy = next(o for o in fills if o.side is Side.BUY)
    assert expected(sources, buy).short_selling == ""  # type: ignore[union-attr]


def test_as_run_reproduces_each_planted_defect(sources) -> None:
    fills = sources.fills()
    gap = next(o for o in fills if sources.ref.instruments[o.instrument_id].issuer_id in SCOPE_GAP_ISSUERS)
    assert as_run(sources, gap) == [] and expected(sources, gap) is not None
    rerun = next(o for o in fills if o.trade_date == date(2026, 8, 20))
    first, second = as_run(sources, rerun)
    assert second.trn == first.trn + "-R1"
    eof = next(o for o in fills if o.fund_id == "EOF" and DEFECTS[0].active(o.trade_date) and as_run(sources, o))
    (bad,) = as_run(sources, eof)
    assert any(f.rule == "V-CAPACITY" for f in validate(bad))


def test_validation_and_gateway_rules(sources) -> None:
    report = expected(sources, sources.fills()[0])
    assert report is not None
    broken = replace(report, instrument="ZZ0000000000", buyer="NOT-AN-LEI", quantity=0, venue="NOPE",
                     short_selling="X", trading_time="yesterday")  # fmt: skip
    rules = {f.rule for f in validate(broken)}
    assert {"V-ISIN", "V-LEI", "V-AMOUNT", "V-VENUE", "V-SHORT", "V-TIME"} <= rules
    early = UK_MARKET.at(report.trade_date, 9, 0)
    assert [f.rule for f in validate(report, submitted_at=early)] == ["V-TIME"]
    gateway = Gateway(sources.leis, sources.instruments)
    ok = UK_MARKET.at(date(2026, 9, 1), 18, 0)
    assert gateway.receive([report], ok) == [(report, None)]
    assert gateway.receive([report], ok)[0][1] == "G-DUPLICATE"
    lapsed = UK_MARKET.at(LAPSE[0], 18, 0)
    assert gateway.receive([replace(report, trn="X-1")], lapsed)[0][1] == "G-LEI-EXEC"
    stranger = replace(report, trn="X-2", instrument=sources.ref.equity_of("US01").id)
    assert gateway.receive([stranger], ok)[0][1] == "G-INSTRUMENT"
    assert gateway.receive([replace(report, action="CANC")], ok)[0][1] is None and report.trn not in gateway.accepted


def test_us_calendar_makes_batches_late_around_us_holidays() -> None:
    # 3 July 2026 is a US federal holiday (Independence Day observed) but a UK working day.
    assert scheduled_submission(date(2026, 7, 2), d8=True) > deadline(date(2026, 7, 2))
    assert scheduled_submission(date(2026, 7, 2), d8=False) <= deadline(date(2026, 7, 2))
    assert deadline(date(2026, 8, 28)).date() == date(2026, 9, 1)  # the UK August bank holiday


def test_existing_controls_find_two_defects_and_the_factory_finds_all(results) -> None:
    rows = {r["defect"]: r for r in results["defects"]}
    assert len(rows) == len(DEFECTS) and all(r["detected_by"] for r in rows.values())
    assert {d for d, r in rows.items() if r["found_by_existing_controls"]} == {"D1", "D7"}
    assert (
        rows["D7"]["days_to_detect"] < 0 and min(rows["D7"]["detected_by"].values()) == rows["D7"]["detected_by"]["C7"]
    )
    assert set(rows["D5"]["detected_by"]) == {"C3"} and rows["D5"]["reports_affected"] == results["never_reported"]
    assert set(rows["D2"]["detected_by"]) == {"C4", "C5"} and rows["D2"]["days_to_detect"] == 1
    assert results["reports_accepted"] == results["reports_produced"] and results["rejections"] == {"G-LEI-EXEC": 100}


def test_remediation_and_draft_notification(quarter, results) -> None:
    fixes = {f.defect: f for f in factory.remediation(quarter)}
    affected = {r["defect"]: r["reports_affected"] for r in results["defects"]}
    assert fixes["D2"].cancels == fixes["D2"].new_reports == affected["D2"]
    assert fixes["D3"].cancels == affected["D3"] and fixes["D3"].new_reports == 0 and "duplicates" in fixes["D3"].reason
    assert fixes["D5"].new_reports == affected["D5"] and "missing" in fixes["D5"].reason
    assert all(f.notify_regulator for f in fixes.values()) and "already corrected" in fixes["D7"].reason
    draft = factory.notification("D4", quarter, prepared=date(2026, 11, 2))
    assert draft.startswith("DRAFT") and "not sent" in draft and "2026-11-02" in draft and REPORTING_ENTITY in draft


def test_thirteenf_report_and_its_controls(scenario) -> None:
    assert thirteenf.reported_value(1_234, 10.555) == 13_025
    assert thirteenf.due_date() == date(2026, 11, 16)
    lines = thirteenf.expected_lines(scenario)
    assert lines and all(isinstance(x.value_usd, int) and x.title_of_class in ("COM", "ADR") for x in lines)
    assert thirteenf.validate(lines) == [] and thirteenf.reconcile(lines, lines) == []
    assert thirteenf.reasonableness(scenario, lines) == []
    result = thirteenf.evaluate(scenario)
    by = {d["defect"]: d["detected_by"] for d in result["defects"]}
    assert result["filing_test"]["required"] and result["findings"]["K1"] == 0
    assert by == {"F1": ["K2"], "F2": ["K2", "K3"], "F3": ["K2"]} and result["lines_as_run"] < result["lines_book"]
    dup = [*lines, lines[0]]
    assert ("K1-DUPLICATE", lines[0].key) in thirteenf.validate(dup)
    bad = replace(lines[0], identifier="ZZ0000000001", shares=0)
    assert {r for r, _ in thirteenf.validate([bad])} == {"K1-IDENTIFIER", "K1-AMOUNT"}
    assert ("K2-SHARES", lines[1].key) in thirteenf.reconcile([replace(lines[1], shares=lines[1].shares + 1)], lines)
