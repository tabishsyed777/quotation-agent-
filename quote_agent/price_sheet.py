"""Price-sheet loader and normalisation."""

from __future__ import annotations

import csv
import io
import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = ["sku", "name", "unit", "unit_price", "tax_rate", "moq", "stock", "lead_time"]

# Common header spellings, mapped to the canonical column names. Anything a
# real price sheet calls these should just work.
COLUMN_ALIASES = {
    "sku": "sku", "code": "sku", "item code": "sku", "itemcode": "sku", "item": "sku",
    "product code": "sku", "part no": "sku", "part no.": "sku", "part number": "sku",
    "name": "name", "item name": "name", "description": "name", "product": "name",
    "product name": "name",
    "aliases": "aliases", "alias": "aliases", "other names": "aliases", "synonyms": "aliases",
    "alt names": "aliases", "aka": "aliases",
    "specification": "specification", "spec": "specification", "details": "specification",
    "unit": "unit", "uom": "unit", "unit of measure": "unit",
    "unit_price": "unit_price", "price": "unit_price", "rate": "unit_price",
    "unit price": "unit_price", "price per unit": "unit_price",
    "tax_rate": "tax_rate", "tax": "tax_rate", "gst": "tax_rate", "gst rate": "tax_rate",
    "tax %": "tax_rate", "tax percent": "tax_rate",
    "moq": "moq", "min qty": "moq", "minimum order": "moq", "min order qty": "moq",
    "minimum order quantity": "moq",
    "stock": "stock", "qty available": "stock", "available": "stock", "in stock": "stock",
    "stock qty": "stock", "qty in stock": "stock", "balance": "stock",
    "lead_time": "lead_time", "lead time": "lead_time", "delivery": "lead_time",
    "dispatch": "lead_time", "dispatch time": "lead_time", "delivery time": "lead_time",
    "lead": "lead_time",
}


def canonical_headers(fieldnames: list[str]) -> dict[str, str]:
    """Map the file's header row to canonical names. Unknown columns are kept
    but ignored; known spellings in any case/spacing are accepted."""
    mapping = {}
    for raw in fieldnames:
        key = (raw or "").strip().lower()
        key = re.sub(r"\s+", " ", key)
        canonical = COLUMN_ALIASES.get(key) or (key.replace(" ", "_") if key in REQUIRED_COLUMNS or key in COLUMN_ALIASES.values() else None)
        if canonical:
            mapping[raw] = canonical
    return mapping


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


def read_csv_rows(fh) -> tuple[list[str], list[dict]]:
    reader = csv.DictReader(fh)
    if reader.fieldnames is None:
        raise PriceSheetError("price sheet is empty")
    mapping = canonical_headers(reader.fieldnames)
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping.values()]
    if missing:
        raise PriceSheetError(
            "price sheet missing columns: " + ", ".join(missing)
            + ". Found: " + ", ".join(reader.fieldnames)
        )
    rows = []
    for raw in reader:
        rows.append({mapping[k]: (v or "").strip() for k, v in raw.items() if k in mapping})
    return reader.fieldnames, rows


def read_xlsx_rows(path: Path) -> tuple[list[str], list[dict]]:
    """First worksheet of an .xlsx file, read without third-party libraries."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in root.findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(
                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
        sheet_name = next(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))
        root = ET.fromstring(z.read(sheet_name))

    def cell_value(c) -> str:
        v = c.find("m:v", ns)
        if v is None:
            inline = c.find("m:is", ns)
            if inline is not None:
                return "".join(t.text or "" for t in inline.iter(
                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
            return ""
        if c.get("t") == "s":
            return shared[int(v.text)]
        return v.text or ""

    rows: list[list[str]] = []
    for row in root.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
        rows.append([cell_value(c) for c in row])
    if not rows:
        raise PriceSheetError("spreadsheet has no rows")
    header = [h.strip() for h in rows[0]]
    mapping = canonical_headers(header)
    missing = [c for c in REQUIRED_COLUMNS if c not in mapping.values()]
    if missing:
        raise PriceSheetError(
            "price sheet missing columns: " + ", ".join(missing) + ". Found: " + ", ".join(header))
    out = []
    for r in rows[1:]:
        if not any(x.strip() for x in r):
            continue
        rec = {}
        for i, h in enumerate(header):
            if h in mapping and i < len(r):
                rec[mapping[h]] = r[i].strip()
        out.append(rec)
    return header, out


def load_price_sheet(path: str | Path) -> list[SheetItem]:
    path = Path(path)
    if not path.exists():
        raise PriceSheetError(f"price sheet not found: {path}")

    if path.suffix.lower() in {".xlsx", ".xlsm"}:
        _, rows = read_xlsx_rows(path)
    else:
        with path.open(encoding="utf-8-sig", newline="") as fh:
            _, rows = read_csv_rows(fh)

    if True:
        items: list[SheetItem] = []
        seen: set[str] = set()
        for lineno, row in enumerate(rows, start=2):
            clean = {k: (v or "").strip() for k, v in row.items()}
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
