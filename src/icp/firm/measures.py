"""How a position converts into shares of its issuer.

Two measures, because the regimes count differently:

* ``long_shares``: beneficial ownership. Shares held, ADRs at their ratio, and rights to acquire shares within 60 days
  (long calls, convertibles) in full. Puts and credit default swaps confer no right to acquire shares.
* ``net_shares``: the delta-adjusted economic position, used for net short positions. Options and convertibles count
  at their delta.

Both return whole shares, so threshold tests can use exact integer arithmetic.
"""

from __future__ import annotations

from icp.firm.model import AssetClass, Instrument


def long_shares(qty: int, inst: Instrument) -> int:
    if qty <= 0:
        return 0
    if inst.asset_class is AssetClass.EQUITY:
        return qty
    if inst.asset_class is AssetClass.ADR:
        return qty * inst.shares_per_unit
    if inst.asset_class in (AssetClass.OPTION, AssetClass.CONVERTIBLE) and inst.exercisable_60d:
        return qty * inst.shares_per_unit
    return 0


def net_shares(qty: int, inst: Instrument) -> int:
    if inst.asset_class is AssetClass.EQUITY:
        return qty
    if inst.asset_class is AssetClass.ADR:
        return qty * inst.shares_per_unit
    if inst.asset_class in (AssetClass.OPTION, AssetClass.CONVERTIBLE):
        return round(qty * inst.shares_per_unit * inst.delta)
    return 0
