"""Maker-checker approvals.

Anything that changes what the platform enforces (a list entry, a rule, an override, an alert threshold) is a
request that someone other than its maker must approve. Approval runs the registered handler exactly once, and every
step lands in the audit chain.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from icp.core.audit import AuditLog
from icp.core.entitlements import Principal, Role

MIN_REASON_CHARS = 10


class ApprovalError(Exception):
    pass


class Status(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


@dataclass
class ApprovalRequest:
    id: str
    kind: str
    payload: dict[str, Any]
    maker: str
    reason: str
    required: int
    approver_roles: frozenset[Role]
    approvals: list[tuple[str, str]] = field(default_factory=list)
    status: Status = Status.PENDING
    rejection: str | None = None
    result: Any = None


class ApprovalQueue:
    def __init__(self, audit: AuditLog) -> None:
        self.audit = audit
        self._requests: dict[str, ApprovalRequest] = {}
        self._handlers: dict[str, Callable[[dict[str, Any]], Any]] = {}

    def on_approved(self, kind: str, handler: Callable[[dict[str, Any]], Any]) -> None:
        self._handlers[kind] = handler

    def submit(
        self,
        kind: str,
        payload: dict[str, Any],
        maker: Principal,
        reason: str,
        *,
        approver_roles: frozenset[Role],
        required: int = 1,
    ) -> ApprovalRequest:
        if len(reason.strip()) < MIN_REASON_CHARS:
            raise ApprovalError(f"a reason of at least {MIN_REASON_CHARS} characters is required")
        if required < 1:
            raise ApprovalError("at least one approval is required")
        request = ApprovalRequest(
            id=f"APR-{len(self._requests) + 1:05d}",
            kind=kind,
            payload=payload,
            maker=maker.user,
            reason=reason.strip(),
            required=required,
            approver_roles=approver_roles,
        )
        self._requests[request.id] = request
        self.audit.append(maker.user, "approval.submitted", request.id, {"kind": kind, "reason": request.reason})
        return request

    def approve(self, request_id: str, approver: Principal) -> ApprovalRequest:
        request = self._pending(request_id)
        if approver.user == request.maker:
            raise ApprovalError("the maker of a request cannot approve it (four eyes)")
        if approver.role not in request.approver_roles:
            raise ApprovalError(f"role {approver.role} cannot approve {request.kind}")
        if any(user == approver.user for user, _ in request.approvals):
            raise ApprovalError(f"{approver.user} has already approved this request")
        request.approvals.append((approver.user, approver.role.value))
        self.audit.append(approver.user, "approval.approved", request.id, {"kind": request.kind})
        if len(request.approvals) >= request.required:
            request.status = Status.APPROVED
            handler = self._handlers.get(request.kind)
            if handler is not None:
                request.result = handler(request.payload)
            self.audit.append("platform", "approval.executed", request.id, {"kind": request.kind})
        return request

    def reject(self, request_id: str, approver: Principal, reason: str) -> ApprovalRequest:
        request = self._pending(request_id)
        if approver.role not in request.approver_roles:
            raise ApprovalError(f"role {approver.role} cannot reject {request.kind}")
        if len(reason.strip()) < MIN_REASON_CHARS:
            raise ApprovalError(f"a reason of at least {MIN_REASON_CHARS} characters is required")
        request.status = Status.REJECTED
        request.rejection = reason.strip()
        self.audit.append(approver.user, "approval.rejected", request.id, {"reason": request.rejection})
        return request

    def get(self, request_id: str) -> ApprovalRequest:
        try:
            return self._requests[request_id]
        except KeyError:
            raise ApprovalError(f"unknown request {request_id}") from None

    def pending(self, kind: str | None = None) -> list[ApprovalRequest]:
        return [r for r in self._requests.values() if r.status is Status.PENDING and (kind is None or r.kind == kind)]

    def _pending(self, request_id: str) -> ApprovalRequest:
        request = self.get(request_id)
        if request.status is not Status.PENDING:
            raise ApprovalError(f"{request_id} is already {request.status}")
        return request
