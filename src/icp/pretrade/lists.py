"""Restricted, watch and grey lists, and short-sale locates.

* Restricted: trading is prohibited; everyone may see the list.
* Watch: trading is allowed but surveilled after the fact (project 3); compliance and surveillance may see it.
* Grey: the most sensitive information (an early approach about a deal). Orders are held for review with a generic
  message, and only compliance officers may read the list, so a held order does not tip anyone off.

Changes go through maker-checker approval. Removing an entry takes two approvals: lifting a restriction by mistake is
the costlier error.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date

from icp.core.approvals import ApprovalQueue, ApprovalRequest
from icp.core.entitlements import Principal, Role, require
from icp.firm.model import ListEntry, Locate

LISTS = ("restricted", "watch", "grey")
READ_PERMISSION = {"restricted": "lists.read.restricted", "watch": "lists.read.watch", "grey": "lists.read.grey"}
APPROVERS = frozenset({Role.COMPLIANCE_OFFICER})


class ListService:
    def __init__(self, entries: Iterable[ListEntry] = ()) -> None:
        self._entries: dict[str, ListEntry] = {e.id: e for e in entries}
        self.version = 0

    def active(self, list_name: str, issuer_id: str, d: date, fund_id: str | None = None) -> ListEntry | None:
        for entry in self._entries.values():
            if (
                entry.list_name == list_name
                and entry.issuer_id == issuer_id
                and entry.active_on(d)
                and (not entry.funds or fund_id is None or fund_id in entry.funds)
            ):
                return entry
        return None

    def entries(self, list_name: str, principal: Principal | None = None, d: date | None = None) -> list[ListEntry]:
        """Entries of one list. With a principal, enforces who may read it."""
        if list_name not in LISTS:
            raise KeyError(list_name)
        if principal is not None:
            require(principal, READ_PERMISSION[list_name])
        return [e for e in self._entries.values() if e.list_name == list_name and (d is None or e.active_on(d))]

    def all_entries(self) -> list[ListEntry]:
        return list(self._entries.values())

    # ------------------------------------------------------------------ change control
    def register(self, queue: ApprovalQueue) -> None:
        queue.on_approved("lists.add", self._apply_add)
        queue.on_approved("lists.remove", self._apply_remove)

    def request_add(
        self, queue: ApprovalQueue, maker: Principal, list_name: str, issuer_id: str, effective: date, reason: str
    ) -> ApprovalRequest:
        require(maker, "lists.change.request")
        if list_name not in LISTS:
            raise KeyError(list_name)
        payload = {"list_name": list_name, "issuer_id": issuer_id, "added": effective.isoformat(), "reason": reason}
        return queue.submit("lists.add", payload, maker, reason, approver_roles=APPROVERS)

    def request_remove(
        self, queue: ApprovalQueue, maker: Principal, entry_id: str, effective: date, reason: str
    ) -> ApprovalRequest:
        require(maker, "lists.change.request")
        if entry_id not in self._entries:
            raise KeyError(entry_id)
        payload = {"entry_id": entry_id, "removed": effective.isoformat()}
        return queue.submit("lists.remove", payload, maker, reason, approver_roles=APPROVERS, required=2)

    def _apply_add(self, payload: dict) -> ListEntry:
        entry = ListEntry(
            id=f"{payload['list_name'][0].upper()}L-{len(self._entries) + 1}",
            list_name=payload["list_name"],
            issuer_id=payload["issuer_id"],
            added=date.fromisoformat(payload["added"]),
            removed=None,
            reason=payload["reason"],
        )
        self._entries[entry.id] = entry
        self.version += 1
        return entry

    def _apply_remove(self, payload: dict) -> ListEntry:
        old = self._entries[payload["entry_id"]]
        new = ListEntry(**{**old.__dict__, "removed": date.fromisoformat(payload["removed"])})
        self._entries[old.id] = new
        self.version += 1
        return new


class LocateBook:
    """Locates per fund, instrument and trade date."""

    def __init__(self, locates: Iterable[Locate] = ()) -> None:
        self._located: dict[tuple[str, str, date], int] = {}
        for loc in locates:
            self.add(loc)

    def add(self, loc: Locate) -> None:
        key = (loc.fund_id, loc.instrument_id, loc.trade_date)
        self._located[key] = self._located.get(key, 0) + loc.quantity

    def located(self, fund_id: str, instrument_id: str, d: date) -> int:
        return self._located.get((fund_id, instrument_id, d), 0)
