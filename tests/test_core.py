from __future__ import annotations

from datetime import date, datetime

import pytest

from icp.core.approvals import ApprovalError, ApprovalQueue, Status
from icp.core.audit import AuditChainError, AuditEvent, AuditLog
from icp.core.calendars import (
    EU_MARKET,
    IN_MARKET,
    UK_MARKET,
    US_MARKET,
    US_SEC,
    easter_sunday,
    is_quarter_end,
    month_end,
    uk_bank_holidays,
    us_federal_holidays,
)
from icp.core.entitlements import PermissionDenied, Principal, Role, can, require
from icp.core.ids import IdFactory, is_valid_isin, isin_check_digit, synthetic_isin

OFFICER = Principal("olu", Role.COMPLIANCE_OFFICER)
OFFICER_2 = Principal("ola", Role.COMPLIANCE_OFFICER)
ANALYST = Principal("ana", Role.COMPLIANCE_ANALYST)
TRADER = Principal("tom", Role.TRADER)


class TestCalendars:
    def test_easter_and_holidays(self) -> None:
        assert easter_sunday(2026) == date(2026, 4, 5)
        federal = us_federal_holidays(2026)
        assert date(2026, 9, 7) in federal  # Labor Day
        assert date(2026, 10, 12) in federal  # Columbus Day: a federal holiday, but the exchanges open
        assert not US_MARKET.is_business_day(date(2026, 9, 7))
        assert US_MARKET.is_business_day(date(2026, 10, 12))
        assert not US_SEC.is_business_day(date(2026, 10, 12))
        assert date(2026, 8, 31) in uk_bank_holidays(2026)

    def test_business_day_arithmetic(self) -> None:
        assert US_SEC.add_business_days(date(2026, 8, 31), 5) == date(2026, 9, 8)  # across Labor Day
        assert US_SEC.add_business_days(date(2026, 10, 5), 5) == date(2026, 10, 13)  # across Columbus Day
        assert US_SEC.roll_forward(date(2026, 11, 14)) == date(2026, 11, 16)
        assert US_SEC.roll_back(date(2026, 11, 15)) == date(2026, 11, 13)
        assert len(US_MARKET.business_days(date(2026, 9, 1), date(2026, 9, 30))) == 21
        assert US_MARKET.add_business_days(date(2026, 9, 4), 0) == date(2026, 9, 4)

    def test_local_times_and_month_ends(self) -> None:
        assert US_SEC.at(date(2026, 11, 16), 22).utcoffset().total_seconds() == -5 * 3600
        assert UK_MARKET.at(date(2026, 7, 7), 15, 30).tzname() == "BST"
        assert IN_MARKET.at(date(2026, 8, 18), 23, 59).tzname() == "IST"
        assert EU_MARKET.is_business_day(date(2026, 9, 7))
        assert month_end(date(2026, 2, 3)) == date(2026, 2, 28)
        assert is_quarter_end(date(2026, 9, 30)) and not is_quarter_end(date(2026, 8, 31))


class TestAudit:
    def test_chain_verifies_and_detects_tampering(self) -> None:
        log = AuditLog(clock=lambda: datetime(2026, 9, 1, 12))
        for i in range(3):
            log.append("ana", "approval.submitted", f"APR-{i}", {"n": i})
        assert log.verify() == 3
        assert len(log.find(action="approval.submitted")) == 3
        assert [e.subject for e in log.find(subject="APR-1")] == ["APR-1"]
        events = list(log)
        log._events[1] = AuditEvent(**{**events[1].__dict__, "actor": "mallory"})
        with pytest.raises(AuditChainError, match="modified"):
            log.verify()
        log._events[1] = events[2]
        with pytest.raises(AuditChainError, match="sequence"):
            log.verify()


class TestEntitlements:
    def test_deny_by_default_and_grey_list(self) -> None:
        assert can(TRADER, "pretrade.check")
        assert not can(TRADER, "lists.read.grey")
        assert can(OFFICER, "lists.read.grey")
        assert not can(ANALYST, "lists.read.grey")
        assert not can(OFFICER, "no.such.permission")
        with pytest.raises(PermissionDenied):
            require(TRADER, "rules.approve")


class TestApprovals:
    def test_four_eyes_roles_and_handler_runs_once(self) -> None:
        queue = ApprovalQueue(AuditLog())
        calls: list[dict] = []
        queue.on_approved("thing", lambda p: calls.append(p) or "done")
        roles = frozenset({Role.COMPLIANCE_OFFICER})
        with pytest.raises(ApprovalError, match="reason"):
            queue.submit("thing", {}, ANALYST, "short", approver_roles=roles)
        with pytest.raises(ApprovalError, match="at least one"):
            queue.submit("thing", {}, ANALYST, "a proper reason", approver_roles=roles, required=0)
        request = queue.submit("thing", {"x": 1}, OFFICER, "a proper reason", approver_roles=roles, required=2)
        with pytest.raises(ApprovalError, match="four eyes"):
            queue.approve(request.id, OFFICER)
        with pytest.raises(ApprovalError, match="cannot approve"):
            queue.approve(request.id, TRADER)
        queue.approve(request.id, OFFICER_2)
        with pytest.raises(ApprovalError, match="already approved"):
            queue.approve(request.id, OFFICER_2)
        assert request.status is Status.PENDING and queue.pending() == [request]
        queue.approve(request.id, Principal("oz", Role.COMPLIANCE_OFFICER))
        assert request.status is Status.APPROVED and request.result == "done" and calls == [{"x": 1}]
        with pytest.raises(ApprovalError, match="already approved"):
            queue.approve(request.id, Principal("oy", Role.COMPLIANCE_OFFICER))

    def test_reject(self) -> None:
        queue = ApprovalQueue(AuditLog())
        request = queue.submit(
            "thing", {}, ANALYST, "a proper reason", approver_roles=frozenset({Role.COMPLIANCE_OFFICER})
        )
        with pytest.raises(ApprovalError, match="cannot reject"):
            queue.reject(request.id, TRADER, "not allowed at all")
        with pytest.raises(ApprovalError, match="reason"):
            queue.reject(request.id, OFFICER, "no")
        queue.reject(request.id, OFFICER, "does not meet the policy")
        assert request.status is Status.REJECTED and queue.pending("thing") == []
        with pytest.raises(ApprovalError, match="unknown"):
            queue.get("APR-99999")


class TestIds:
    def test_isins(self) -> None:
        assert is_valid_isin("US0378331005")  # the textbook example of the ISIN check digit
        assert not is_valid_isin("US0378331006")
        assert not is_valid_isin("short")
        assert isin_check_digit("US037833100") == 5
        with pytest.raises(ValueError):
            isin_check_digit("bad")
        isin = synthetic_isin(42)
        assert isin.startswith("ZZ") and is_valid_isin(isin)
        with pytest.raises(ValueError):
            synthetic_isin(-1)
        ids = IdFactory()
        assert [ids.next("ORD"), ids.next("ORD"), ids.next("ALT")] == ["ORD-000001", "ORD-000002", "ALT-000001"]
