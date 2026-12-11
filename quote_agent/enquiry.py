"""Enquiry parsing.

Two paths:
  1. `extract_enquiry()` — deterministic heuristics, works offline and is the
     fallback when no model is available. It errs on the side of leaving
     fields empty (null) rather than guessing.
  2. `build_prompt_bundle()` — packages the enquiry + price sheet + rules into
     a single prompt so an LLM can fill the same structure. The result is
     validated by `validate_extraction()` before it may reach pricing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from pathlib import Path

from .quantities import normalise_quantities

EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"(?:(?:\+|00)\d{1,3}[\s\-]?)?(?:\(?\d{2,5}\)?[\s\-]?)?\d{3,5}[\s\-]?\d{3,5}")

QTY_UNIT = re.compile(
    r"(?P<qty>-?\d+(?:[.,]\d+)?)\s*(?P<unit>"
    r"pieces|piece|pcs|pc|nos|no|units|unit|sets|set|pairs|pair|"
    r"boxes|box|cartons|carton|packs|pack|packets|packet|pkt|rolls|roll|"
    r"kgs|kg|kilograms|kilogram|grams|gram|gms|gm|g|"
    r"litres|litre|liters|liter|ltrs|ltr|lt|l|metres|metre|meters|meter|mtrs|mtr|m)"
    r"(?:\s+of\s+\d+)?\b",
    re.IGNORECASE,
)

DATE_PATTERNS = [
    r"\b(\d{4}-\d{2}-\d{2})\b",
    r"\b(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4})\b",
    r"\b(\d{1,2}(?:st|nd|rd|th)?\s+(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*,?\s*\d{2,4})\b",
    r"\b((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}(?:st|nd|rd|th)?\s*,?\s*\d{2,4})\b",
]

LOCATION_CUES = [
    r"(?:deliver(?:y)?\s+(?:to|at)|ship(?:ping)?\s+to|consign(?:ee)?\s+to|site\s+(?:at|address)|delivery\s+address)\s*[:\-]?\s*(?P<loc>[^\n.;]{3,90})",
    r"(?:location|destination|city)\s*[:\-]\s*(?P<loc>[^\n.;]{2,60})",
]

NAME_CUES = [
    r"(?:Company|Organisation|Organization|Firm)\s*[:\-]\s*(?P<name>[A-Z][A-Za-z&. \-]{2,60})",
    r"(?:^|\n)\s*from\s*:\s*(?P<name>[A-Z][A-Za-z .'\-]{2,60})",
    r"(?:my\s+name\s+is|this\s+is|i\s+am)\s+(?P<name>[A-Z][A-Za-z.'\-]*(?:\s+[A-Z][A-Za-z.'\-]*){0,3})",
    r"(?:regards|thanks|thank\s+you|sincerely)[,\s]*\n\s*(?P<name>[A-Z][A-Za-z.'\-]*(?:\s+[A-Z][A-Za-z.'\-]*){0,3})",
    r"(?:^|\n)\s*name\s*[:\-]\s*(?P<name>[A-Z][A-Za-z .'\-]{2,60})",
]

COMPANY_HINT = re.compile(r"\b(?:pvt\.?\s*ltd|private\s+limited|llp|industries|enterprises|engineering|traders|corporation|corp|inc|ltd)\b", re.IGNORECASE)

LANG_RANGES = {
    "hi": ("\u0900", "\u097F"),
    "mr": ("\u0900", "\u097F"),
    "gu": ("\u0A80", "\u0AFF"),
    "ta": ("\u0B80", "\u0BFF"),
    "te": ("\u0C00", "\u0C7F"),
    "kn": ("\u0C80", "\u0CFF"),
    "bn": ("\u0980", "\u09FF"),
    "ar": ("\u0600", "\u06FF"),
}


ROMANISED_HINTS = {
    "hi": {"kripya", "krpya", "bhejein", "bhejiye", "chahiye", "karna", "krna",
           "kitna", "nicho", "diye", "hai", "nahi", "jaldi", "dhanyavad", "kijiye"},
    "mr": {"krupaya", "pahije", "kitit", "khali", "dilelya", "krupya", "majhe", "aahe"},
}


def detect_language(text: str, default: str = "en") -> str:
    for lang, (lo, hi) in LANG_RANGES.items():
        if any(lo <= ch <= hi for ch in text):
            return lang
    words = {w.strip(".,:;()").lower() for w in re.findall(r"[A-Za-z]+", text)}
    for lang, hints in ROMANISED_HINTS.items():
        if len(words & hints) >= 2:
            return lang
    return default


def _norm_date(raw: str) -> str | None:
    """Return ISO date where unambiguous; otherwise raw with a flag note."""
    s = raw.strip().rstrip(".")
    if m := re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s):
        return s
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000 if y < 70 else 1900
        if a > 12 and b <= 12:
            d, mo = a, b
        elif b > 12 and a <= 12:
            d, mo = b, a
        elif a == b:
            d, mo = a, b            # 12/12/2026 is the same date either way
        else:
            return None  # ambiguous dd/mm vs mm/dd — do not guess
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"
        return None
    months = {m[:3]: i for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
    m = re.search(r"(\d{1,2})[a-z]{0,2}\s+([a-z]{3,})[a-z]*\s*,?\s*(\d{2,4})", s, re.I)
    if m and m.group(2)[:3].lower() in months:
        y = int(m.group(3)); y += 2000 if y < 100 else 0
        return f"{y:04d}-{months[m.group(2)[:3].lower()]:02d}-{int(m.group(1)):02d}"
    m = re.search(r"([a-z]{3,})[a-z]*\s+(\d{1,2})[a-z]{0,2},?\s*(\d{2,4})", s, re.I)
    if m and m.group(1)[:3].lower() in months:
        y = int(m.group(3)); y += 2000 if y < 100 else 0
        return f"{y:04d}-{months[m.group(1)[:3].lower()]:02d}-{int(m.group(2)):02d}"
    return None


@dataclass
class ExtractedItem:
    description: str
    quantity: float | None
    unit: str | None
    source_line: str


@dataclass
class Enquiry:
    customer_name: str | None = None
    contact_person: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    delivery_location: str | None = None
    required_date: str | None = None
    required_date_raw: str | None = None
    language: str = "en"
    items: list[ExtractedItem] = field(default_factory=list)
    missing_fields: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    raw_text: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["items"] = [asdict(i) if not isinstance(i, dict) else i for i in self.items]
        return d


BULLET = re.compile(r"^\s*(?:[-*•>]|\d{1,2}\s*[.)])\s+")

# A bare leading number is a quantity only when it is not a dimension.
DIMENSION_WORDS = ("inch", "in", "mm", "cm", "m", "x", "gauge", "ml", "l", "ft", "kg", "g",
                   "x", "dia", "diameter", "size", "grade", "no", "no.")
LEADING_QTY = re.compile(r"^\s*(?P<qty>-?\d{1,9}(?:[.,]\d+)?)\s+(?P<rest>\S.*)$")
TRAILING_UNIT = re.compile(r"\s+(?:pcs|pc|pieces|nos|units|sets|pairs)\s*$", re.IGNORECASE)


def _clean_piece(piece: str) -> tuple[str, bool]:
    raw = piece.strip()
    bulleted = bool(BULLET.match(raw))
    piece = raw.strip(" \t*•>")
    # a leading dash is a bullet marker only when followed by a space ("- 5 pcs"),
    # otherwise it is a negative sign and must survive
    piece = re.sub(r"^-[ \t]+", "", piece)
    piece = re.sub(r"^\d{1,2}\s*[.)]\s+", "", piece)   # "1. " list numbering
    return piece.strip(), bulleted


def _iter_lines(text: str):
    for chunk in re.split(r"[\n\r]+", text):
        got = [_clean_piece(p) for p in re.split(r"[;•·]", chunk)]
        yield [(t, b) for t, b in got if t]


def _inline_chunks(line: str) -> list[str]:
    """Split 'need 5 boxes of bolts and 10 boxes of wheels' into two items."""
    parts = re.split(r"\s+(?:and|&|,)\s+(?=(?:\d|half|one|two|three)\b)", line, flags=re.I)
    if len(parts) == 1:
        parts = re.split(r"(?<=[a-z0-9\)])\s+(?=\d+\s*(?:pcs|pc|pieces|nos|box|boxes|pack|packs|set|sets|kg|kgs)\b)",
                         line, flags=re.I)
    if len(parts) == 1:
        parts = re.split(r",\s*(?=\d+\s*(?:pcs|pc|pieces|nos|box|boxes|pack|packs|set|sets|kg|kgs)\b)",
                         line, flags=re.I)
    if len(parts) == 1:
        # "Cutting Wheel 4 inch, 6 box of 25" and "..., 6 box of 25, 3 pcs"
        parts = re.split(r"(?<=[a-z0-9\)]),?\s+(?=\d+\s+(?:box|boxes|pack|packs|carton|cartons)\s+of\s+\d)",
                         line, flags=re.I)
    return [p for p in parts if p.strip()]


def _extract_items(text: str) -> list[ExtractedItem]:
    items: list[ExtractedItem] = []
    for chunks in _iter_lines(text):
        if not chunks:
            continue
        flat, bullet_flags = [], []
        for chunk_text, bulleted in chunks:
            for piece in _inline_chunks(chunk_text):
                if piece:
                    flat.append(piece)
                    bullet_flags.append(bulleted)
        i = 0
        while i < len(flat):
            line, bulleted = flat[i], bullet_flags[i]
            item = _parse_item_line(line, bulleted=bulleted)
            # "Cutting Wheel 4 inch" / "6 box of 25" on consecutive lines: the
            # first line names it, the second gives the quantity.
            if item is not None and item.quantity is None and i + 1 < len(flat):
                nxt = flat[i + 1]
                if _parse_item_line(nxt, bulleted=bullet_flags[i + 1]) is None and QTY_UNIT.match(nxt):
                    merged = _parse_item_line(f"{line}, {nxt}", bulleted=False)
                    if merged is not None:
                        items.append(merged)
                        i += 2
                        continue
            if item is not None:
                items.append(item)
            i += 1
    return items


ITEM_HEADER = re.compile(r"(?i)^(need|needed|required|list|items?|requirement|order|enquiry)\b\s*[:\-]?\s*$")


def _parse_item_line(line: str, bulleted: bool = False) -> ExtractedItem | None:
    if EMAIL.search(line) or re.fullmatch(r"[+\d\s\-()]{7,}", line.strip()):
        return None
    if ITEM_HEADER.match(line.strip()):
        return None

    m = QTY_UNIT.search(line)
    if m:
        qty = float(m.group("qty").replace(",", "."))
        unit = m.group("unit")
        desc = (line[: m.start()] + " " + line[m.end():]).strip(" ,.:-–—")
        desc = re.sub(r"^(?:of\s+)", "", desc, flags=re.I)
    else:
        # "4 cut off wheels" — a quantity with no unit, or a bare product name
        # in a list. Both are kept, with the gaps left visible.
        lead = LEADING_QTY.match(line)
        next_word = ""
        if lead:
            words = lead.group("rest").split()
            next_word = words[0].lower().strip(".,") if words else ""
        if lead and next_word not in DIMENSION_WORDS and len(lead.group("rest")) >= 3:
            qty = float(lead.group("qty").replace(",", "."))
            unit = None
            desc = TRAILING_UNIT.sub("", lead.group("rest")).strip(" ,.:-–—")
        elif (bulleted and len(line.split()) >= 2) or re.search(r"\b\d+\s*(?:pcs|pieces|nos|units)\b", line):
            qty = None
            unit = None
            desc = line.strip(" ,.:-–—")
        else:
            return None
    desc = re.sub(r"\b(?:please|kindly|need|required|delivery|by|before|asap|urgently)\b.*$",
                  "", desc, flags=re.I).strip(" ,.:-–—")
    desc = re.sub(r"\bqty\s*[:\-]?\s*$", "", desc, flags=re.I).strip(" ,.:-–—")
    if len(desc) < 3:        return None
    return ExtractedItem(description=desc, quantity=qty, unit=unit, source_line=line)


def _parse_required_date(text: str) -> tuple[str | None, str | None]:
    """Find the delivery date in free text.

    Accepts dd/mm/yyyy, yyyy-mm-dd, 20 Dec 2026, Dec 20, 2026. When day and
    month are both <= 12 the order is genuinely ambiguous (05/06/2026), so we
    return None and let the reviewer ask instead of guessing.
    """
    candidates = []
    for pat in DATE_PATTERNS:
        for m in re.finditer(pat, text, re.IGNORECASE):
            candidates.append((m.start(), m.group(1)))
    if not candidates:
        return None, None
    # prefer a date near an explicit delivery cue
    cue = re.search(r"(?:required\s+by|needed\s+by|deliver(?:y)?\s+by|deliver(?:y)?\s+on|"
                    r"latest\s+by|by|before|need\s+by)\b", text, re.IGNORECASE)
    if cue:
        candidates.sort(key=lambda c: abs(c[0] - cue.start()))
    raw = candidates[0][1]
    return _norm_date(raw), raw


def extract_enquiry(text: str, default_language: str = "en") -> Enquiry:
    original_text = text
    text = normalise_quantities(text)
    e = Enquiry(raw_text=original_text, language=detect_language(original_text, default_language))

    if m := EMAIL.search(text):
        e.contact_email = m.group(0)
    # phone: pick longest plausible non-email digit string
    best_phone = None
    for cand in re.findall(r"(?:\+\d{1,3}[\s\-]?)?\d(?:[\d\s\-]{7,13})\d", text):
        digits = re.sub(r"\D", "", cand)
        if 10 <= len(digits) <= 13 and (best_phone is None or len(digits) > len(re.sub(r"\D", "", best_phone))):
            best_phone = cand.strip()
    e.contact_phone = best_phone

    # Customer identity: prefer a company name; keep a person's name as the
    # signatory. Never invent one — leave null if nothing is stated.
    company = None
    person = None

    m = re.search(r"(?im)^\s*(?:company|organisation|organization|firm)\s*[:\-]\s*(.{2,80})$", text)
    if m:
        company = m.group(1).strip()

    if company is None:
        m = re.search(
            r"(?i:we\s+are|i\s+am\s+from|this\s+is)\s+"
            r"(?P<name>[A-Z][A-Za-z&.'\-]*(?:\s+[A-Z][A-Za-z&.'\-]*){0,4})",
            text,
        )
        if m:
            phrase = m.group("name").strip()
            # "This is Anita from ..." introduces a person, not a company.
            if not re.match(r"(?i)^(this\s+is|i\s+am)\b", m.group(0).strip()):
                company = phrase

    if company and company.lower().startswith("we are "):
        company = re.sub(r"(?i)^we\s+are\s+", "", company)
        company = re.split(r",|\s+from\b|\s+based\b|\s+in\b", company)[0].strip()

    # "This is Anita from Nakoda Traders" — the company follows the person.
    if company is None:
        m = re.search(
            r"(?i:(?:this\s+is|i\s+am|i'm|here\s+is)\s+[A-Z][A-Za-z.'\-]+(?:\s+[A-Z][A-Za-z.'\-]+)?)"
            r"\s+(?:from|of|at)\s+([A-Z][A-Za-z0-9&.'\- ]{2,60})",
            text,
        )
        if m:
            company = re.split(r",|\s+godo|\s+godown|\s+in\b|\s+at\b", m.group(1))[0].strip()

    if company and re.match(r"(?i)^(we\s+are|this\s+is|i\s+am)\b", company):
        company = re.sub(r"(?i)^(we\s+are|this\s+is|i\s+am(?:\s+from)?)\s+", "", company).strip()

    if company:
        company = re.split(r"\s+(?:godown|godo\b)", company, flags=re.I)[0].strip(" ,.")

    if company is None:
        m = re.search(
            r"([A-Z][A-Za-z&.\- ]{2,60}(?:Pvt\.?\s*Ltd|Private\s+Limited|LLP|Industries|"
            r"Enterprises|Engineering(?:\s+Works)?|Traders|Corporation|Corp|Ltd))",
            text,
        )
        if m:
            company = m.group(1).strip()

    for pattern in NAME_CUES:
        m = re.search(pattern, text, re.MULTILINE)
        if m:
            name = m.group("name").strip()
            if not EMAIL.search(name):
                person = name
                break

    if company is None:
        m = re.search(r"(?i)\b(?:company|customer)\s+(?:is|:)\s+([A-Z][A-Za-z&.\- ]{2,60})", text)
        if m:
            company = m.group(1).strip(" .,")
    if company is None and person is not None:
        # "From: Rahul Deshmukh" is a person; using it as the customer name
        # would be wrong, so it stays a signatory only.
        person_is_company = bool(COMPANY_HINT.search(person))
        if person_is_company:
            company = person
    e.customer_name = company
    e.contact_person = person

    for pattern in LOCATION_CUES:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            e.delivery_location = m.group("loc").strip(" ,.:-–—")
            break

    iso, raw = _parse_required_date(text)
    e.required_date, e.required_date_raw = iso, raw
    if raw and iso is None:
        e.notes.append(
            f"Required date {raw!r} is ambiguous (day/month order) — confirm with the customer."
        )

    e.items = _extract_items(text)

    if not e.customer_name:
        e.missing_fields.append("customer_name")
    if not e.contact_email and not e.contact_phone:
        e.missing_fields.append("contact")
    if not e.delivery_location:
        e.missing_fields.append("delivery_location")
    if not e.required_date:
        e.missing_fields.append("required_date")
    if not e.items:
        e.missing_fields.append("items")
    return e


# Decision (merge review item 5): pasted text only. An .eml wrapper or a .csv of
# message rows hides attachments and history, so it is not accepted either —
# the user pastes the body.
SUPPORTED_TEXT_SUFFIXES = {".txt", ".md", ""}
REFUSED_WRAPPERS = {".eml": "an email export (it hides attachments and quoted history)"}
UNSUPPORTED = {
    ".pdf": "PDF", ".jpg": "an image", ".jpeg": "an image", ".png": "an image",
    ".heic": "an image", ".docx": "a Word document", ".doc": "a Word document",
    ".xlsx": "a spreadsheet", ".xls": "a spreadsheet",
}


def read_enquiry_file(path: str | Path) -> str:
    """Read an enquiry file, or refuse clearly.

    Text files are read directly. PDFs, images and Office documents are *not*
    parsed by this tool: guessing at a scanned or handwritten list is exactly
    the kind of invention the brief forbids, so we say so instead.
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"enquiry not found: {path}")
    suffix = p.suffix.lower()
    if suffix in REFUSED_WRAPPERS:
        raise ValueError(
            f"{p.name} is {REFUSED_WRAPPERS[suffix]}. Paste the message text instead. "
            "No quotation was produced."
        )
    if suffix in UNSUPPORTED:
        raise ValueError(
            f"{p.name} is {UNSUPPORTED[suffix]}, which this tool cannot read reliably. "
            "Paste the text, or transcribe it and mark every field you had to guess. "
            "No quotation was produced."
        )
    if suffix not in SUPPORTED_TEXT_SUFFIXES:
        raise ValueError(f"{p.name}: unsupported file type {suffix!r}. Paste the enquiry text instead.")
    text = p.read_text(encoding="utf-8", errors="replace")
    return read_pasted_text(text)


def read_pasted_text(text: str) -> str:
    """Sanity-check pasted enquiry text. Empty or enormous pastes are refused."""
    if not text or not text.strip():
        raise ValueError("The enquiry text is empty. Paste the message body. "
                         "No quotation was produced.")
    if len(text) > 200_000:
        raise ValueError(
            f"The pasted text is {len(text):,} characters, which is too large for one "
            "enquiry. Paste only the current message, not the whole thread. "
            "No quotation was produced."
        )
    return text


def validate_extraction(data: dict) -> tuple[dict, list[str]]:
    """Validate a model-produced extraction before it is allowed near pricing.

    Every numeric and identity field must be traceable to the enquiry text;
    fields the model could not ground must be null.
    """
    problems: list[str] = []
    text = (data.get("raw_text") or "").lower()
    cleaned = dict(data)
    cleaned.setdefault("items", [])

    for i, item in enumerate(cleaned["items"]):
        desc = (item.get("description") or "").strip()
        if not desc:
            problems.append(f"item[{i}]: empty description")
            continue
        first_word = desc.split()[0].lower() if desc.split() else ""
        if first_word and first_word not in text:
            problems.append(f"item[{i}]: description {desc!r} not found in the enquiry text")
        q = item.get("quantity")
        if q is not None and str(int(q) if float(q).is_integer() else q) not in text.replace(",", ""):
            problems.append(f"item[{i}]: quantity {q} does not appear in the enquiry text")

    for key in ("customer_name", "delivery_location", "required_date"):
        val = cleaned.get(key)
        if val and str(val).lower() not in text:
            problems.append(f"{key}: {val!r} does not appear in the enquiry text")

    return cleaned, problems


def build_prompt_bundle(enquiry_text: str, price_sheet_rows: list[dict], config: dict) -> dict:
    return {
        "system_prompt_file": "prompts/system_prompt.md",
        "business_config": config,
        "price_sheet": price_sheet_rows,
        "enquiry": enquiry_text,
        "output_schema_file": "schemas/quote_draft.schema.json",
        "instructions": (
            "Extract only what the enquiry states. Leave unknown fields null. "
            "Match items to SKUs using EXACT / POSSIBLE / NOT FOUND. Do not "
            "compute totals — emit amounts only via the pricing engine's "
            "`calculation` block. Return JSON only."
        ),
    }
