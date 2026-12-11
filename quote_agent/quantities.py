"""Quantity notation normalisation.

Customers write "1k", "2 dozen", "1,00,000" and "½". We normalise those to a
plain number *before* extraction, and we reject quantities that cannot be a
sensible order line (zero, negative, fractional pieces).

Normalising notation is safe. Converting units is not — that stays in
`units.py` and is never automatic.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

# 1k, 1.5k, 10K, 1 kg is NOT a multiplier — require the k to stand alone
THOUSAND = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*[kK](?![gG][a-zA-Z])(?=\s|$)")
MILLION = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:mn|mio|million)\b", re.IGNORECASE)
LAC = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:lac|lakh|lakhs)\b", re.IGNORECASE)
DOZEN = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*dozen\b", re.IGNORECASE)
INDIAN_GROUPING = re.compile(r"\b\d{1,2}(?:,\d{2}){1,2},\d{3}\b")
# Fractions: only when both sides are small ("1/2", "3/4"). A date like
# 20/12/2026 and a dimension like 100 x 1.2 x 16 mm must never be touched.
FRACTION = re.compile(r"(?<![\d./])(\d{1,2})\s*/\s*(\d{1,2})(?![\d./])")

DISCRETE_UNITS = {
    "pcs", "pc", "pieces", "piece", "nos", "no", "unit", "units", "set",
    "sets", "pair", "pairs", "box", "boxes", "pack", "packs", "carton",
    "cartons", "roll", "rolls", "packet", "packets", "pkt",
}


def _fmt(value: Decimal) -> str:
    """Plain digits only — Decimal('1000').normalize() is '1E+3'."""
    if value == value.to_integral_value():
        return str(value.quantize(Decimal("1")))
    return format(value.normalize(), "f")


DIMENSION_MULT = re.compile(
    r"\d+(?:\.\d+)?(?:\s*[xX×]\s*\d+(?:\.\d+)?)+(?:\s*(?:mm|cm|inch|in|m))?", re.IGNORECASE)


def _guard_dimensions(fn):
    """Apply a rewrite everywhere except inside dimension strings."""
    def inner(match_text: str) -> str:
        placeholders: list[str] = []

        def stash(m):
            placeholders.append(m.group(0))
            return f"\x00{len(placeholders) - 1}\x00"

        guarded = DIMENSION_MULT.sub(stash, match_text)
        guarded = fn(guarded)
        for i, original in enumerate(placeholders):
            guarded = guarded.replace(f"\x00{i}\x00", original)
        return guarded
    return inner


def normalise_quantities(text: str) -> str:
    """Rewrite quantity notation into plain numbers. Never changes a unit."""
    return _guard_dimensions(_normalise_inner)(text)


def _normalise_inner(text: str) -> str:
    out = text
    out = THOUSAND.sub(lambda m: _fmt(Decimal(m.group(1)) * 1000), out)
    out = MILLION.sub(lambda m: _fmt(Decimal(m.group(1)) * 1_000_000), out)
    out = LAC.sub(lambda m: _fmt(Decimal(m.group(1)) * 100_000), out)
    out = DOZEN.sub(lambda m: _fmt(Decimal(m.group(1)) * 12), out)
    out = INDIAN_GROUPING.sub(lambda m: m.group(0).replace(",", ""), out)
    out = FRACTION.sub(
        lambda m: _fmt(Decimal(m.group(1)) / Decimal(m.group(2)))
        if Decimal(m.group(1)) < Decimal(m.group(2)) else m.group(0), out)
    return out


def quantity_problem(quantity: float | None, unit: str | None) -> str | None:
    """Return a reason string if the quantity cannot be a valid order line."""
    if quantity is None:
        return None  # already handled as "missing quantity"
    try:
        q = Decimal(str(quantity))
    except InvalidOperation:
        return "not a number"
    if q <= 0:
        return "zero or negative"
    if q != q.to_integral_value():
        u = (unit or "").strip().lower().rstrip("s")
        if u in {x.rstrip("s") for x in DISCRETE_UNITS} or not unit:
            return "fractional for a countable unit"
    return None
