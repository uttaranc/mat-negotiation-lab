"""Exact money for authority and limit decisions (DEV-04, plan Section 7.1).

Currency USD, precision $0.01. Amounts enter as int, str or Decimal and never
pass through floating point. Notional is kept unrounded for every authority
and limit comparison; it is rounded half-even to cents only for display and
records.
"""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext

CURRENCY = "USD"
CENT = Decimal("0.01")


class MoneyError(ValueError):
    pass


def dec(value) -> Decimal:
    if isinstance(value, (bool, float)):
        raise MoneyError("money must not pass through floating point; pass str, int or Decimal")
    if isinstance(value, Decimal):
        d = value
    elif isinstance(value, int):
        d = Decimal(value)
    elif isinstance(value, str):
        try:
            d = Decimal(value.replace(",", "").strip())
        except InvalidOperation as exc:
            raise MoneyError(f"not a number: {value!r}") from exc
    else:
        raise MoneyError(f"unsupported money type: {type(value).__name__}")
    if not d.is_finite():
        raise MoneyError("money must be finite")
    return d


def notional(shares: int, price) -> Decimal:
    """Shares times price, exact and unrounded."""
    if isinstance(shares, bool) or not isinstance(shares, int):
        raise MoneyError("shares must be an integer")
    with localcontext() as ctx:
        ctx.prec = 60
        return Decimal(shares) * dec(price)


def cents(amount_cents: int) -> Decimal:
    """A threshold held as integer cents, as an exact dollar Decimal."""
    if isinstance(amount_cents, bool) or not isinstance(amount_cents, int):
        raise MoneyError("thresholds are held as integer cents")
    return Decimal(amount_cents).scaleb(-2)


def to_record(amount) -> str:
    """Rounded half-even to cents, for records only; never for decisions."""
    return str(dec(amount).quantize(CENT, rounding=ROUND_HALF_EVEN))


def display(amount) -> str:
    return f"${dec(amount).quantize(CENT, rounding=ROUND_HALF_EVEN):,.2f}"
