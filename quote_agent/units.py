"""Unit parsing and comparison.

The agent must never convert units silently. This module only decides whether
two ways of writing a unit are *the same selling basis*; it never multiplies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

PIECE_WORDS = {"piece", "pieces", "pc", "pcs", "nos", "no", "unit", "units", "each", "ea"}
KG_WORDS = {"kg", "kgs", "kilogram", "kilograms"}
G_WORDS = {"g", "gm", "gms", "gram", "grams"}
L_WORDS = {"l", "lt", "ltr", "litre", "liter", "litres", "liters"}
M_WORDS = {"m", "mtr", "meter", "metre", "meters", "metres"}
SET_WORDS = {"set", "sets"}
PAIR_WORDS = {"pair", "pairs"}
BOX_WORDS = {"box", "boxes", "carton", "cartons", "case", "cases"}
PACK_WORDS = {"pack", "packs", "packet", "packets", "pkt"}
ROLL_WORDS = {"roll", "rolls"}

FAMILIES = [
    ("piece", PIECE_WORDS),
    ("mass_g", KG_WORDS | G_WORDS),
    ("volume_l", L_WORDS),
    ("length_m", M_WORDS),
    ("set", SET_WORDS),
    ("pair", PAIR_WORDS),
    ("box", BOX_WORDS),
    ("pack", PACK_WORDS),
    ("roll", ROLL_WORDS),
]

UNIT_TAIL = re.compile(
    r"^(?P<lead>.*?)\b(?P<unit>pieces|piece|pcs|pc|nos|units|unit|sets|set|pairs|pair|"
    r"boxes|box|cartons|carton|packs|pack|packets|packet|pkt|rolls|roll|"
    r"kgs|kg|kilograms|kilogram|grams|gram|gms|gm|g|"
    r"litres|litre|liters|liter|ltrs|ltr|lt|l|"
    r"metres|metre|meters|meter|mtrs|mtr|m|ea|each)\b\s*$",
    re.IGNORECASE,
)

CONTAINER_FAMILIES = {"box", "pack", "roll"}

FAMILY_LABEL = {
    "piece": "piece",
    "mass_g": "kg",
    "volume_l": "litre",
    "length_m": "metre",
    "set": "set",
    "pair": "pair",
    "box": "box",
    "pack": "pack",
    "roll": "roll",
}

PACK_OF = re.compile(r"\b(?:box|pack|packet|carton|case|pkt)\s+of\s+(\d+)\b", re.IGNORECASE)
MULTIPLIER = re.compile(r"\b(\d{2,6})\s*(?:pcs|pc|pieces|nos)\b", re.IGNORECASE)
SIZE_ATTR = re.compile(r"\bsize\s*\d{1,3}\b", re.IGNORECASE)


@dataclass(frozen=True)
class Unit:
    raw: str
    family: str | None          # "piece", "mass_g", "box", ...
    pack_size: int | None       # e.g. "1000 pcs" -> 1000, "box of 25" -> 25
    container: str | None       # "box", "pack", None
    normalised: str


def canonical_word(word: str) -> tuple[str | None, str | None]:
    w = word.strip().lower()
    for family, words in FAMILIES:
        if w in words:
            container = family if family in {"box", "pack", "roll"} else None
            return family, container
    return None, None


def parse_unit(text: str | None) -> Unit:
    raw = (text or "").strip()
    if not raw:
        return Unit(raw=raw, family=None, pack_size=None, container=None, normalised="")

    t = raw.lower().replace("–", "-").replace("×", "x")
    t = SIZE_ATTR.sub(" ", t)

    pack_size = None
    container = None

    # "box of 25", "pack of 100"
    m = PACK_OF.search(t)
    if m:
        pack_size = int(m.group(1))
        container = re.match(r"\b(box|pack|packet|carton|case|pkt)\b", m.group(0).lower()).group(1)

    # "1000 pcs" / "10 pcs" at the start
    if pack_size is None:
        m2 = re.match(r"^\s*(\d{2,6})\s*(?:pcs|pc|pieces|nos)\b", t)
        if m2:
            pack_size = int(m2.group(1))

    # trailing unit word
    m3 = UNIT_TAIL.match(t)
    family, trailing_container = (None, None)
    if m3:
        family, trailing_container = canonical_word(m3.group("unit"))
        if container is None and trailing_container:
            container = trailing_container
    if family is None:
        # fall back: look for any known unit word anywhere
        for word in re.findall(r"[a-z]+", t):
            fam, cont = canonical_word(word)
            if fam:
                family = fam
                container = container or cont
                break

    label = FAMILY_LABEL.get(family or "", family or "unit")
    normalised = label
    if pack_size:
        normalised = f"{pack_size} {label}"
    if container and container not in {"box", "pack", "roll"}:
        normalised = f"{label}/{container}"

    return Unit(raw=raw, family=family, pack_size=pack_size, container=container, normalised=normalised)


def compare_units(enquiry_unit: str | None, sku_unit: str | None) -> tuple[str, str]:
    """Return (verdict, explanation).

    verdict is one of:
      "same"        — same selling basis, no conversion needed
      "pack_basis"  — same physical family but the SKU is sold in a pack/multiple
                      of the enquiry unit; a conversion would be required
      "different"   — physically different unit (kg vs piece)
      "unknown"     — could not parse one of them
    """
    e = parse_unit(enquiry_unit)
    s = parse_unit(sku_unit)

    if not enquiry_unit or not sku_unit or e.family is None or s.family is None:
        return "unknown", f"Could not map units: enquiry {enquiry_unit!r} vs sheet {sku_unit!r}."

    if e.family != s.family:
        return "different", (
            f"Enquiry is in {FAMILY_LABEL.get(e.family, e.family)} ({e.raw}), "
            f"the sheet prices per {s.normalised}. That conversion is not automatic."
        )

    e_pack, s_pack = e.pack_size or 1, s.pack_size or 1

    # The enquiry and the sheet use the same container ("boxes" vs "box of 25"):
    # the quantity is directly usable, only the printed basis differs, and the
    # SKU's own unit is printed on the quote.
    if e.family in CONTAINER_FAMILIES and e.family == s.family and e_pack <= 1 and s_pack > 1:
        return "same", f"Both in {FAMILY_LABEL.get(s.family, s.family)} — sheet basis is {s.normalised}."

    # Same container and the same pack size.
    if e.family == s.family and e_pack == s_pack:
        return "same", f"Both in {s.normalised}."

    # A loose pack word ("pack of 5000") matches the sheet's unit exactly.
    if e.family == "pack" and s_pack > 1 and e_pack == s_pack:
        return "same", f"Both in {s.normalised}."

    # Enquiry in single pieces, sheet sold in a large multiple.
    if s_pack > 1 and e_pack <= 1:
        return "pack_basis", (
            f"Sheet price is per {s.normalised}; the enquiry asks in single "
            f"{FAMILY_LABEL.get(e.family, 'units')}. Confirm how many units the customer "
            "actually needs before quoting."
        )

    # Enquiry uses a vague pack with no size.
    if e.family == "pack" and e_pack <= 1:
        return "pack_basis", (
            f"Enquiry says \"pack\" but not how many; the sheet sells per {s.normalised}. "
            "Confirm the pack size."
        )

    # Both are pack sizes but different ones.
    if (e_pack, e.container) != (s_pack, s.container):
        return "pack_basis", (
            f"Enquiry unit {e.raw!r} does not match the sheet's selling basis {s.normalised}. "
            "Confirm the packing before quoting."
        )

    return "same", f"Both in {s.normalised}."
