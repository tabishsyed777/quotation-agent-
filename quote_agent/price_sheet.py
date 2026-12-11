"""Price-sheet loader and normalisation."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = ["sku", "name", "unit", "unit_price", "tax_rate", "moq", "stock", "lead_time"]


class PriceSheetError(ValueError):
    pass


@dataclass
class SheetItem:
    sku: str
    name: str
    aliases: list[str] = field(default_factory=list)
    specification: str = ""
    unit: str = ""
    unit_price: Decimal | None = None
    tax_rate: Decimal | None = None
    moq: Decimal | None = None
    stock: Decimal | None = None  # None = unknown, 0 = out of stock
    lead_time: str = ""
    raw: dict = field(default_factory=dict)

    @property
    def priceable(self) -> bool:
        return self.unit_price is not None and self.unit_price > 0

    def to_dict(self) -> dict:
        return {
            "sku": self.sku,
            "name": self.name,
            "aliases": self.aliases,
            "specification": self.specification,
            "unit": self.unit,
            "unit_price": float(self.unit_price) if self.unit_price is not None else None,
            "tax_rate": float(self.tax_rate) if self.tax_rate is not None else None,
            "moq": float(self.moq) if self.moq is not None else None,
            "stock": float(self.stock) if self.stock is not None else None,
            "lead_time": self.lead_time,
        }


def _num(value: str | None, *, allow_blank=True) -> Decimal | None:
    if value is None:
        return None
    value = value.strip().replace(",", "").replace("₹", "")
    if value == "":
        return None if allow_blank else Decimal("0")
    try:
        return Decimal(value)
    except InvalidOperation as e:
        raise PriceSheetError(f"not a number: {value!r}") from e


def split_aliases(value: str | None) -> list[str]:
    if not value:
        return []
    out = []
    for part in value.replace("|", ";").split(";"):
        a = part.strip()
        if a:
            out.append(a)
    return out


def load_price_sheet(path: str | Path) -> list[SheetItem]:
    path = Path(path)
    if not path.exists():
        raise PriceSheetError(f"price sheet not found: {path}")
    with path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise PriceSheetError("price sheet is empty")
        headers = [h.strip().lower() for h in reader.fieldnames]
        missing = [c for c in REQUIRED_COLUMNS if c not in headers]
        if missing:
            raise PriceSheetError(f"price sheet missing columns: {', '.join(missing)}")

        items: list[SheetItem] = []
        seen: set[str] = set()
        for lineno, row in enumerate(reader, start=2):
            clean = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
            sku = clean.get("sku", "")
            if not sku:
                continue
            if sku.upper() in seen:
                raise PriceSheetError(f"duplicate SKU {sku!r} on line {lineno}")
            seen.add(sku.upper())
            tax = _num(clean.get("tax_rate"))
            if tax is not None and not (0 <= tax <= 100):
                raise PriceSheetError(f"tax_rate out of range for {sku}: {tax}")
            items.append(
                SheetItem(
                    sku=sku,
                    name=clean.get("name", ""),
                    aliases=split_aliases(clean.get("aliases")),
                    specification=clean.get("specification", ""),
                    unit=clean.get("unit", ""),
                    unit_price=_num(clean.get("unit_price")),
                    tax_rate=tax,
                    moq=_num(clean.get("moq")),
                    stock=_num(clean.get("stock")),
                    lead_time=clean.get("lead_time", ""),
                    raw=clean,
                )
            )
    if not items:
        raise PriceSheetError("price sheet has no usable rows")
    return items


def alias_conflicts(items: list[SheetItem]) -> dict[str, list[str]]:
    """Alias string -> SKUs sharing it. Shared aliases cannot yield EXACT matches."""
    index: dict[str, list[str]] = {}
    for it in items:
        for a in it.aliases:
            index.setdefault(a.lower(), []).append(it.sku)
    return {a: skus for a, skus in index.items() if len(skus) > 1}
