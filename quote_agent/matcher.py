"""Item → SKU matching.

Deliberately conservative: ambiguity is surfaced, never resolved by guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .price_sheet import SheetItem, alias_conflicts
from .units import compare_units

EXACT, POSSIBLE, NOT_FOUND = "EXACT", "POSSIBLE", "NOT_FOUND"

STOP = {
    "the", "a", "an", "of", "for", "and", "or", "in", "to", "with", "please",
    "need", "want", "require", "required", "nos", "pcs", "pc", "pack", "box",
    "boxes", "qty", "quantity", "each", "no", "per", "size", "mm", "inch",
}

GENERIC = {"grade", "plated", "steel", "material", "type", "colour", "color"}


def _stem(t: str) -> str:
    """Very light stemming — enough for wheel/wheels, cut/cutting, box/boxes."""
    if t.isdigit() or any(c.isdigit() for c in t):
        return t
    for suf in ("ings", "ing", "es", "s"):
        if len(t) > 4 and t.endswith(suf):
            return t[: -len(suf)]
    return t


def tokens(text: str, stem: bool = True) -> list[str]:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9\.\-x ]+", " ", text)
    out = []
    for t in text.split():
        t = t.strip(".-")
        if not t or t in STOP:
            continue
        out.append(_stem(t) if stem else t)
    out = [t for t in out if t not in STOP]
    return out


def _contains_phrase(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    pattern = r"(?<![a-z0-9])" + re.escape(needle.lower()) + r"(?![a-z0-9])"
    return re.search(pattern, haystack) is not None


def _attr_tokens(item: SheetItem) -> set[str]:
    toks = set(tokens(item.specification)) | set(tokens(item.name))
    return {t for t in toks if len(t) >= 2 and t not in GENERIC and not any(c.isdigit() for c in t)}


def _siblings(item: SheetItem, items: list[SheetItem]) -> list[SheetItem]:
    """Other SKUs sharing at least two name words — i.e. a range it belongs to."""
    base = set(tokens(item.name))
    return [
        o for o in items
        if o.sku != item.sku and len(base & set(tokens(o.name))) >= 2
    ]


def _distinguishing(item: SheetItem, other: SheetItem) -> set[str]:
    """Non-numeric attributes that separate two SKUs of the same range."""
    return _attr_tokens(item) - _attr_tokens(other)


def _unstated_distinguishers(description: str, item: SheetItem,
                             competitors: list[SheetItem]) -> list[str]:
    """Attributes that would tell this SKU apart from a rival candidate, which
    the customer did not write down. If any remain, the match is not certain."""
    desc = (description or "").lower()
    gaps: list[str] = []
    for rival in competitors:
        # a rival is only a real alternative if it shares the product noun
        if not (set(tokens(item.name)) - _attr_tokens(rival)) & set(tokens(rival.name)):
            continue
        for tok in sorted(_distinguishing(item, rival)):
            if not _contains_phrase(desc, tok) and tok not in gaps:
                gaps.append(tok)
    return gaps


@dataclass
class Candidate:
    sku: str
    name: str
    score: float
    reason: str


@dataclass
class Match:
    description: str
    status: str
    sku: str | None = None
    candidates: list[Candidate] = field(default_factory=list)
    unit_verdict: str = "unknown"
    unit_note: str = ""
    gaps: list[str] = field(default_factory=list)
    reason: str = ""
    stock_short: bool = False


def _texts(item: SheetItem) -> list[str]:
    return [item.sku, item.name, *item.aliases]


def score_item(description: str, item: SheetItem, conflict_aliases: set[str]) -> tuple[float, str]:
    """Return (score, reason). 0.95+ means an exact product identity hit."""
    d = description.lower().strip()
    d_tokens = set(tokens(description))
    if not d_tokens:
        return 0.0, "no usable words"

    # 1. SKU code mentioned verbatim
    if _contains_phrase(d, item.sku):
        return 1.0, f"SKU code {item.sku} appears in the enquiry"

    best = 0.0
    reason = ""

    # 2. exact alias / name phrase
    for text in _texts(item):
        tl = text.lower().strip()
        if len(tl) < 3:
            continue
        if _contains_phrase(d, tl):
            if tl in conflict_aliases:
                return 0.55, f"alias {text!r} is shared with another SKU"
            # longer, more specific names outrank generic one-word aliases
            specific = 0.9 + min(0.09, 0.012 * len(tokens(text)))
            if specific >= best:
                best = specific
                reason = f"enquiry names {text!r} exactly"

    # 2b. compound-name rule: every informative word of the SKU name is present
    if not reason:
        name_tokens = {t for t in tokens(item.name) if not any(c.isdigit() for c in t)}
        digit_tokens = {t for t in tokens(item.name) if any(c.isdigit() for c in t)}
        if name_tokens and name_tokens <= d_tokens and not (digit_tokens and not (digit_tokens & d_tokens)):
            best = max(best, 0.95)
            reason = f"enquiry uses the full product name {item.name!r}"

    # 2c. word-order-insensitive alias/name containment
    if not reason:
        for text in [*item.aliases, item.name]:
            tt = {t for t in tokens(text) if not any(c.isdigit() for c in t)}
            if len(tt) >= 2 and tt <= d_tokens and tt not in ({t for t in tokens(item.name) if not any(c.isdigit() for c in t)},):
                best = max(best, 0.93)
                reason = f"enquiry contains every word of {text!r}"
                break

    # 3. token overlap on the canonical name
    name_tokens = set(tokens(item.name))
    if name_tokens:
        overlap = len(d_tokens & name_tokens) / len(name_tokens)
        if overlap >= 0.8 and best < 0.9:
            best = max(best, 0.8)
            reason = reason or f"{overlap:.0%} of the product-name words appear"
        elif overlap >= 0.5:
            best = max(best, 0.6)
            reason = reason or f"partial name match ({overlap:.0%} of words)"

    # 4. fuzzy similarity (typos)
    sim = max(SequenceMatcher(None, d, t.lower()).ratio() for t in _texts(item) if len(t) > 3)
    if sim >= 0.82:
        best = max(best, 0.85)
        reason = reason or f"close spelling ({sim:.0%})"

    return best, reason


def match_item(description: str, items: list[SheetItem], threshold: float = 0.6) -> Match:
    conflicts = set(alias_conflicts(items).keys())
    scored: list[tuple[float, str, SheetItem]] = []
    for it in items:
        s, reason = score_item(description, it, conflicts)
        if s >= threshold:
            scored.append((s, reason, it))
    scored.sort(key=lambda x: (-x[0], x[2].sku))

    if not scored:
        return Match(description=description, status=NOT_FOUND,
                     reason="No SKU in the price sheet plausibly matches this wording.")

    top_score = scored[0][0]
    top = [x for x in scored if x[0] == top_score]

    # Prefer the most specific tie: if one name is a strict superset of another,
    # the longer (more constrained) product wins.
    if len(top) > 1:
        def specificity(x):
            name = x[2].name.lower()
            return (len(name), sum(1 for other in top if name != other[2].name.lower()
                                   and other[2].name.lower() in name))
        top.sort(key=specificity, reverse=True)

    match = Match(description=description, status=POSSIBLE)

    if top_score < 0.9:
        item = top[0][2]
        if len(top) == 1 and top_score >= 0.8:
            match.candidates = [Candidate(item.sku, item.name, top_score, top[0][1])]
            match.reason = "Only one plausible SKU, but the wording is not the exact product name."
            match.gaps = _unstated_distinguishers(description, item, _siblings(item, items))
            return match
        pool = [x for x in scored if x[0] >= max(0.6, top_score - 0.15)][:4]
        match.candidates = [Candidate(it.sku, it.name, sc, rs) for sc, rs, it in pool]
        match.reason = (
            f"{len(pool)} SKUs match this wording; the enquiry does not identify one."
            if len(pool) > 1 else "Match is plausible but not certain."
        )
        return match

    # --- strong hit(s) at >= 0.9
    # If one candidate's name contains every word of the others, it is the more
    # specific product and the customer's wording identifies it.
    if len(top) > 1:
        sets = [(x[2], {t for t in tokens(x[2].name) if not any(c.isdigit() for c in t)}) for x in top]
        supersets = [it for it, ts in sets if all(ts >= os for _, os in sets)]
        if len(supersets) == 1:
            top = [(sc, rs, it) for sc, rs, it in top if it.sku == supersets[0].sku]

    item = top[0][2]

    # Still ambiguous: another SKU scores just as well and is not a subset name.
    if len(top) > 1 and not top[1][2].name.lower() in item.name.lower():
        pool = top[:4]
        match.candidates = [Candidate(it.sku, it.name, sc, rs) for sc, rs, it in pool]
        match.reason = f"{len(pool)} SKUs match this wording equally; the enquiry does not identify one."
        return match

    # Plausible rivals (>=0.6) that this SKU must be told apart from.
    # A specific alias ("M12 bolt" vs "M12 SS bolt") exists precisely to name a
    # narrower product, so rival gaps matter mainly for generic hits.
    alias_hit = any(_contains_phrase(description.lower(), a.lower()) for a in item.aliases)
    rivals = [it for sc, _, it in scored
              if it.sku != item.sku and sc >= (max(0.6, top_score - 0.1) if not alias_hit else 0.9)]
    gaps = _unstated_distinguishers(description, item, rivals)
    if gaps:
        match.gaps = gaps
        match.candidates = [Candidate(item.sku, item.name, top_score, top[0][1])]
        match.reason = (
            f"Wording points to {item.sku} ({item.name}), but the enquiry does not state "
            f"{', '.join(gaps)}, which is what separates it from {rivals[0].sku} ({rivals[0].name}). "
            "Confirm before quoting."
        )
        return match

    match.status = EXACT
    match.sku = item.sku
    match.reason = top[0][1]
    return match


def attach_unit_check(match: Match, enquiry_unit: str | None, items: list[SheetItem]) -> Match:
    sku = match.sku or (match.candidates[0].sku if match.candidates else None)
    if sku is None:
        match.unit_verdict = "unknown"
        match.unit_note = "No SKU to compare units against."
        return match
    item = next(i for i in items if i.sku == sku)
    verdict, note = compare_units(enquiry_unit, item.unit)
    match.unit_verdict = verdict
    match.unit_note = note
    if verdict in {"different", "pack_basis"} and match.status == EXACT:
        match.status = POSSIBLE
        match.reason = f"{match.reason} | {note}" if match.reason else note
    return match
