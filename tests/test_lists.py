from __future__ import annotations

from datetime import date

import pytest

from icp.core.approvals import ApprovalError, ApprovalQueue
from icp.core.audit import AuditLog
from icp.core.entitlements import PermissionDenied, Principal, Role
from icp.firm.reference import list_entries
from icp.pretrade.lists import ListService

ANALYST = Principal("ana", Role.COMPLIANCE_ANALYST)
OFFICER = Principal("olu", Role.COMPLIANCE_OFFICER)
OFFICER_2 = Principal("ola", Role.COMPLIANCE_OFFICER)


def test_who_may_read_which_list() -> None:
    lists = ListService(list_entries())
    assert len(lists.entries("restricted", Principal("t", Role.TRADER))) == 3
    with pytest.raises(PermissionDenied):
        lists.entries("watch", Principal("t", Role.TRADER))
    with pytest.raises(PermissionDenied):
        lists.entries("grey", ANALYST)
    assert [e.id for e in lists.entries("grey", OFFICER, date(2026, 8, 20))] == ["GL-1"]
    assert lists.entries("grey", OFFICER, date(2026, 9, 4)) == []
    with pytest.raises(KeyError):
        lists.entries("pink")
    assert lists.active("restricted", "US20", date(2026, 8, 28)) is None
    assert lists.active("restricted", "US20", date(2026, 8, 27)) is not None


def test_changes_need_approval_and_removal_needs_two() -> None:
    lists, queue = ListService(list_entries()), ApprovalQueue(AuditLog())
    lists.register(queue)
    with pytest.raises(PermissionDenied):
        lists.request_add(queue, Principal("t", Role.TRADER), "restricted", "US40", date(2026, 9, 1), "a reason here")
    add = lists.request_add(queue, ANALYST, "restricted", "US40", date(2026, 9, 1), "Firm mandated on a placement")
    assert lists.active("restricted", "US40", date(2026, 9, 2)) is None
    queue.approve(add.id, OFFICER)
    entry = lists.active("restricted", "US40", date(2026, 9, 2))
    assert entry is not None and lists.version == 1
    remove = lists.request_remove(queue, ANALYST, entry.id, date(2026, 9, 10), "Placement closed and announced")
    queue.approve(remove.id, OFFICER)
    assert lists.active("restricted", "US40", date(2026, 9, 11)) is not None  # one approval is not enough
    with pytest.raises(ApprovalError):
        queue.approve(remove.id, OFFICER)
    queue.approve(remove.id, OFFICER_2)
    assert lists.active("restricted", "US40", date(2026, 9, 11)) is None and lists.version == 2
    with pytest.raises(KeyError):
        lists.request_remove(queue, ANALYST, "NOPE", date(2026, 9, 10), "a reason here")
    with pytest.raises(KeyError):
        lists.request_add(queue, ANALYST, "pink", "US40", date(2026, 9, 1), "a reason here")
    assert len(lists.all_entries()) == len(list_entries()) + 1
