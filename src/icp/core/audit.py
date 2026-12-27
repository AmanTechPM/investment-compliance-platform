"""An append-only, hash-chained audit log.

Each event stores the hash of the event before it, so editing, reordering or deleting any event breaks every hash
after it. ``verify`` walks the chain and names the first event that does not match. Given a path, the log also writes
each event to a file, one JSON object per line, before it accepts the next one, and verifies the whole chain when it
reads the file back. One process owns a file at a time.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

GENESIS = "0" * 64


class AuditChainError(Exception):
    """The chain does not verify: an event was changed, removed or reordered."""


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@dataclass(frozen=True)
class AuditEvent:
    seq: int
    ts: str
    actor: str
    action: str
    subject: str
    details: dict[str, Any]
    prev_hash: str
    hash: str

    def body(self) -> dict[str, Any]:
        out = asdict(self)
        out.pop("hash")
        return out


class AuditLog:
    """The audit chain, in memory or backed by an append-only file."""

    def __init__(self, clock: Callable[[], datetime] | None = None, path: str | Path | None = None) -> None:
        self._events: list[AuditEvent] = []
        self._clock = clock or (lambda: datetime.now(UTC))
        self._lock = threading.Lock()
        self._path = Path(path) if path is not None else None
        if self._path is not None and self._path.exists():
            self._events = self._read(self._path)
            self.verify()

    @staticmethod
    def _read(path: Path) -> list[AuditEvent]:
        events = []
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            try:
                events.append(AuditEvent(**json.loads(line)))
            except (json.JSONDecodeError, TypeError):
                raise AuditChainError(f"line {number} of {path.name} is not a complete audit event") from None
        return events

    def _write(self, event: AuditEvent) -> None:
        if self._path is None:
            return
        with self._path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(canonical_json(asdict(event)) + "\n")
            f.flush()
            os.fsync(f.fileno())

    def append(self, actor: str, action: str, subject: str, details: dict[str, Any] | None = None) -> AuditEvent:
        with self._lock:
            prev = self._events[-1].hash if self._events else GENESIS
            body = {
                "seq": len(self._events),
                "ts": self._clock().isoformat(),
                "actor": actor,
                "action": action,
                "subject": subject,
                "details": json.loads(canonical_json(details or {})),
                "prev_hash": prev,
            }
            event = AuditEvent(**body, hash=sha256_hex(canonical_json(body)))
            self._write(event)  # first, so an event that could not be stored is not accepted
            self._events.append(event)
            return event

    def verify(self) -> int:
        """Check every link; return the number of events verified."""
        prev = GENESIS
        for i, event in enumerate(self._events):
            if event.seq != i or event.prev_hash != prev:
                raise AuditChainError(f"event {i} is out of sequence or not linked to the event before it")
            if sha256_hex(canonical_json(event.body())) != event.hash:
                raise AuditChainError(f"event {i} ({event.action}) was modified after it was written")
            prev = event.hash
        return len(self._events)

    def find(self, action: str | None = None, subject: str | None = None) -> list[AuditEvent]:
        return [
            e
            for e in self._events
            if (action is None or e.action == action) and (subject is None or e.subject == subject)
        ]

    def __iter__(self) -> Iterator[AuditEvent]:
        return iter(self._events)

    def __len__(self) -> int:
        return len(self._events)
