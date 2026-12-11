"""Deterministic quotation arithmetic. Never let a language model do this."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING

TWOPLACES = Decimal("0.01")


def D(x) -> Decimal:
    """Parse a number to Decimal via str to avoid float artefacts."""
    if isinstance(x, Decimal):
        return x
    if x is None or x == "":
        raise ValueError("missing numeric value")
    return Decimal(str(x))


def money(x: Decimal, rounding: dict | None = None) -> Decimal:
    rounding = rounding or {"mode": "nearest", "to": 0.01}
    step = D(rounding.get("to", 0.01))
    mode = rounding.get("mode", "nearest")
    if mode == "none":
        return x
    q = x / step
    if mode == "up":
        return (q.to_integral_value(rounding=ROUND_CEILING) * step).quantize(TWOPLACES)
    return (q.quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step).quantize(TWOPLACES)


# ---------------------------------------------------------------- discounts
def slab_percent(basis_value: Decimal, config: dict) -> tuple[Decimal, dict | None]:
    """Return (percent, slab) for the first slab whose min<=value<max."""
    slabs = sorted(config["discount"].get("slabs", []), key=lambda s: D(s["min_value"]))
    for slab in slabs:
        lo = D(slab["min_value"])
        hi = slab.get("max_value")
        if basis_value >= lo and (hi is None or basis_value < D(hi)):
            return D(slab["percent"]), slab
    return Decimal("0"), None


def discount_percent_for_order(merch_base: Decimal, config: dict) -> tuple[Decimal, dict | None]:
    """Discount percent to apply. Config decides line vs order basis."""
    if config["discount"].get("basis", "line_value") == "order_value":
        return slab_percent(merch_base, config)
    return Decimal("0"), None


# ---------------------------------------------------------------- line maths
@dataclass
class LineResult:
    rate: Decimal
    gross: Decimal
    discount_percent: Decimal
    discount_amount: Decimal
    net: Decimal
    tax_rate: Decimal
    tax_amount: Decimal
    line_total: Decimal


def compute_line(
    quantity: Decimal,
    unit_price: Decimal,
    tax_rate: Decimal,
    discount_percent: Decimal,
    rounding: dict | None,
) -> LineResult:
    rate = money(unit_price, rounding)
    gross = money(rate * quantity, rounding)
    disc = money(gross * discount_percent / Decimal("100"), rounding)
    net = gross - disc
    tax = money(net * tax_rate / Decimal("100"), rounding)
    return LineResult(
        rate=rate,
        gross=gross,
        discount_percent=discount_percent,
        discount_amount=disc,
        net=net,
        tax_rate=tax_rate,
        tax_amount=tax,
        line_total=net + tax,
    )


# ---------------------------------------------------------------- freight
def compute_freight(merch_net: Decimal, cfg: dict) -> tuple[Decimal | None, str]:
    """Return (amount, note). None amount means unresolved — never guess."""
    f = cfg["freight"]
    mode = f["mode"]
    if mode == "flat":
        return money(D(f.get("flat_amount") or 0), cfg.get("rounding")), "flat rate"
    if mode == "free_above":
        free = f.get("free_above")
        if free is not None and merch_net >= D(free):
            return Decimal("0.00"), f"free above {cfg['currency']} {free:,.2f}"
        return money(D(f.get("flat_amount") or 0), cfg.get("rounding")), "below free-freight threshold"
    if mode == "per_kg":
        return None, "per-kg freight requires shipment weight, which the enquiry did not state"
    if mode == "zone_table":
        return None, "zone-based freight requires a confirmed delivery zone"
    if mode == "quote_separately":
        return None, "freight is quoted separately by the logistics desk"
    return None, f"unknown freight mode {mode!r}"


def compute_packing(merch_net: Decimal, cfg: dict) -> tuple[Decimal, str]:
    p = cfg.get("packing") or {"mode": "included"}
    mode = p.get("mode", "included")
    if mode == "flat":
        return money(D(p.get("flat_amount") or 0), cfg.get("rounding")), "flat packing charge"
    if mode == "percent_of_merchandise":
        pct = D(p.get("percent") or 0)
        return money(merch_net * pct / Decimal("100"), cfg.get("rounding")), f"{pct}% of merchandise"
    return Decimal("0.00"), "packing included"


# ---------------------------------------------------------------- quote maths
def quantity_slab_percent(quantity: Decimal, config: dict) -> tuple[Decimal, dict | None]:
    """Slabs keyed on per-line quantity ('5% at 500 or more of an item')."""
    return slab_percent(quantity, config)


def compute_quote(lines: list[dict], cfg: dict) -> dict:
    """lines: [{quantity, unit_price, tax_rate}] — validated by the caller.

    Returns every figure the draft needs plus any warnings raised by the
    arithmetic (e.g. slab boundary oddities).
    """
    rounding = cfg.get("rounding")
    warnings: list[str] = []

    qty = [D(l["quantity"]) for l in lines]
    prices = [D(l["unit_price"]) for l in lines]
    taxes = [D(l.get("tax_rate") or 0) for l in lines]

    merch_gross = sum((money(p * q, rounding) for p, q in zip(prices, qty)), Decimal("0.00"))

    basis = cfg["discount"].get("basis", "line_value")
    order_pct, order_slab = discount_percent_for_order(merch_gross, cfg)

    results: list[LineResult] = []
    percents = set()
    for p, q, t in zip(prices, qty, taxes):
        if basis == "order_value":
            line_pct = order_pct
        elif basis == "line_quantity":
            line_pct = quantity_slab_percent(q, cfg)[0]
        else:
            line_pct = slab_percent(money(p * q, rounding), cfg)[0]
        percents.add(line_pct)
        results.append(compute_line(q, p, t, line_pct, rounding))

    merch_net = sum((r.net for r in results), Decimal("0.00"))
    total_discount = sum((r.discount_amount for r in results), Decimal("0.00"))

    freight, freight_note = compute_freight(merch_net, cfg)
    packing, packing_note = compute_packing(merch_net, cfg)

    tax_cfg = cfg.get("tax") or {}
    taxable_freight = freight if (freight is not None and tax_cfg.get("apply_to_freight", True)) else Decimal("0")
    freight_tax_rate = (
        D(tax_cfg.get("single_rate") or 0)
        if tax_cfg.get("mode") == "single"
        else (max(taxes) if taxes else Decimal("0"))
    )
    freight_tax = money((taxable_freight or Decimal("0")) * freight_tax_rate / Decimal("100"), rounding)
    packing_tax_rate = D(tax_cfg.get("single_rate") or 0) if tax_cfg.get("mode") == "single" else (max(taxes) if taxes else Decimal("0"))
    packing_tax = money(
        (packing if tax_cfg.get("apply_to_packing", True) else Decimal("0")) * packing_tax_rate / Decimal("100"),
        rounding,
    )

    merch_tax = sum((r.tax_amount for r in results), Decimal("0.00"))
    tax_total = merch_tax + freight_tax + packing_tax

    if total_discount == 0 and basis in {"order_value", "line_value", "line_quantity"}:
        warnings.append("No discount slab was reached; no discount applied.")
    elif total_discount > 0 and len(percents) > 1:
        warnings.append(
            "Discount applies to some lines but not others: "
            + ", ".join(f"{pct:g}%" for pct in sorted(percents)) + "."
        )
    if freight is not None and freight > 0 and freight_note.startswith("below"):
        warnings.append(f"Freight of {cfg['currency']} {freight:,.2f} applied ({freight_note}).")

    goods_total = merch_net + (freight or Decimal("0")) + packing
    grand_total = goods_total + tax_total if freight is not None else None

    if freight is None:
        warnings.append(f"Freight unresolved: {freight_note}. Total withheld until resolved.")

    return {
        "lines": results,
        "merchandise_gross": money(merch_gross, rounding),
        "merchandise_net": money(merch_net, rounding),
        "discount_percent": (order_pct if basis == "order_value"
                             else (next(iter(percents)) if len(percents) == 1 else None)),
        "discount_amount": money(total_discount, rounding),
        "discount_basis": basis,
        "discount_slab": order_slab,
        "freight": freight,
        "freight_note": freight_note,
        "packing": packing,
        "packing_note": packing_note,
        "tax_merchandise": money(merch_tax, rounding),
        "tax_freight": freight_tax,
        "tax_packing": packing_tax,
        "tax_total": money(tax_total, rounding),
        "grand_total": money(grand_total, rounding) if grand_total is not None else None,
        "resolved": freight is not None,
        "warnings": warnings,
    }
