"""Identifiers: ISIN check digits and deterministic counters.

Synthetic ISINs use the user-assigned country prefix ``ZZ``, so they are well-formed (the check digit validates) but
can never match a real security.
"""

from __future__ import annotations

import string
from collections import defaultdict

_BASE36 = string.digits + string.ascii_uppercase


def isin_check_digit(body: str) -> int:
    """Check digit for an 11-character ISIN body (ISO 6166: letters to numbers, then Luhn)."""
    if len(body) != 11 or not body.isalnum() or (not body.isupper() and not body.isdigit()):
        raise ValueError(f"not an ISIN body: {body!r}")
    digits = "".join(str(_BASE36.index(c)) for c in body)
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return (10 - total % 10) % 10


def is_valid_isin(isin: str) -> bool:
    if len(isin) != 12 or not isin[:2].isalpha() or not isin[:2].isupper() or not isin[-1].isdigit():
        return False
    try:
        return isin_check_digit(isin[:11]) == int(isin[-1])
    except ValueError:
        return False


def synthetic_isin(n: int, prefix: str = "ZZ") -> str:
    """A valid ISIN in the never-assigned ``ZZ`` namespace, numbered ``n``."""
    if n < 0:
        raise ValueError("n must be non-negative")
    digits = []
    for _ in range(9):
        n, r = divmod(n, 36)
        digits.append(_BASE36[r])
    if n:
        raise ValueError("n is too large for a 9-character ISIN body")
    body = prefix + "".join(reversed(digits))
    return body + str(isin_check_digit(body))


class IdFactory:
    """Deterministic, readable identifiers: ``next("ORD")`` returns ``ORD-000001``, then ``ORD-000002``."""

    def __init__(self) -> None:
        self._counters: defaultdict[str, int] = defaultdict(int)

    def next(self, prefix: str) -> str:
        self._counters[prefix] += 1
        return f"{prefix}-{self._counters[prefix]:06d}"
