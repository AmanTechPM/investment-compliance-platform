"""Roles and permissions.

Entitlements are deny-by-default: a permission names the roles that hold it, and anything unlisted is refused. The
grey list is the sensitive case: only compliance officers (and auditors) may read it, and nothing a trader sees may
reveal that an issuer is on it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    TRADER = "trader"
    PORTFOLIO_MANAGER = "portfolio_manager"
    COMPLIANCE_ANALYST = "compliance_analyst"
    COMPLIANCE_OFFICER = "compliance_officer"
    SURVEILLANCE_ANALYST = "surveillance_analyst"
    SURVEILLANCE_SUPERVISOR = "surveillance_supervisor"
    AUDITOR = "auditor"
    EMPLOYEE = "employee"  # any member of staff, for requests about their own personal trading


@dataclass(frozen=True)
class Principal:
    user: str
    role: Role


class PermissionDenied(Exception):
    pass


_FRONT_OFFICE = frozenset({Role.TRADER, Role.PORTFOLIO_MANAGER})
_COMPLIANCE = frozenset({Role.COMPLIANCE_ANALYST, Role.COMPLIANCE_OFFICER})
_SURVEILLANCE = frozenset({Role.SURVEILLANCE_ANALYST, Role.SURVEILLANCE_SUPERVISOR})

PERMISSIONS: dict[str, frozenset[Role]] = {
    "pretrade.check": _FRONT_OFFICE | _COMPLIANCE,
    "pretrade.explain.full": _COMPLIANCE | {Role.AUDITOR},
    "pretrade.override.request": _FRONT_OFFICE,
    "pretrade.override.approve": frozenset({Role.COMPLIANCE_OFFICER}),
    "lists.read.restricted": frozenset(Role),
    "lists.read.watch": _COMPLIANCE | _SURVEILLANCE | {Role.AUDITOR},
    "lists.read.grey": frozenset({Role.COMPLIANCE_OFFICER, Role.AUDITOR}),
    "lists.change.request": _COMPLIANCE,
    "lists.change.approve": frozenset({Role.COMPLIANCE_OFFICER}),
    "rules.propose": _COMPLIANCE,
    "rules.approve": frozenset({Role.COMPLIANCE_OFFICER}),
    "disclosure.read": _COMPLIANCE | {Role.AUDITOR},
    "disclosure.filing.approve": frozenset({Role.COMPLIANCE_OFFICER}),
    "surveillance.work": _SURVEILLANCE,
    "surveillance.close_escalated": frozenset({Role.SURVEILLANCE_SUPERVISOR}),
    "surveillance.calibration.approve": frozenset({Role.SURVEILLANCE_SUPERVISOR, Role.COMPLIANCE_OFFICER}),
    "audit.read": frozenset({Role.AUDITOR, Role.COMPLIANCE_OFFICER}),
    "reporting.read": _COMPLIANCE | {Role.AUDITOR},
    "reporting.remediate": _COMPLIANCE,
    "reporting.notify.approve": frozenset({Role.COMPLIANCE_OFFICER}),
    "radar.read": _COMPLIANCE | _SURVEILLANCE | {Role.AUDITOR},
    "radar.triage": _COMPLIANCE,
    "radar.signoff": frozenset({Role.COMPLIANCE_OFFICER}),
    "pa.request": frozenset(Role),
    "pa.review": _COMPLIANCE | {Role.AUDITOR},
    "pa.exception.approve": frozenset({Role.COMPLIANCE_OFFICER}),
}


def can(principal: Principal, permission: str) -> bool:
    return principal.role in PERMISSIONS.get(permission, frozenset())


def require(principal: Principal, permission: str) -> None:
    if not can(principal, permission):
        raise PermissionDenied(f"{principal.user} ({principal.role}) lacks {permission}")
