"""Append-only audit log for every draft produced.

One JSON object per quote, written to `logs/quotes.jsonl`. It records what was
asked, which sheet rows and prices were used, what the agent computed, who has
to approve, and when. No customer-facing text is logged beyond the enquiry
itself, and the log is never read back to price anything — a missing sheet can
never be replaced by remembered values.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_PATH = Path("logs/quotes.jsonl")


def enquiry_fingerprint(enquiry_text: str, customer_name: str | None) -> str:
    """Stable id for duplicate submission detection (same text, same customer)."""
    h = hashlib.sha256()
    h.update((customer_name or "").strip().lower().encode())
    h.update(b"\x00")
    h.update(" ".join(enquiry_text.split()).lower().encode())
    return h.hexdigest()[:16]


def find_duplicates(fingerprint: str, path: str | Path | None = None) -> list[dict]:
    path = Path(path or DEFAULT_PATH)
    if not path.exists():
        return []
    hits = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                continue
            if record.get("enquiry_fingerprint") == fingerprint:
                hits.append(record)
    return hits


def next_sequence(log_path: str | Path | None, prefix: str, yyyymm: str,
                  fmt: str = "{prefix}-{yyyy}{mm}-{seq:04d}") -> int:
    """Next quote sequence for this prefix and month, from the audit log.

    Keeps numbers unique when several drafts are produced in one month, without
    needing a database. If the format has no {seq}, numbering is left to the
    approver and 0 is returned.
    """
    if "{seq" not in fmt:
        return 0
    path = Path(log_path or DEFAULT_PATH)
    if not path.exists():
        return 1
    highest = 0
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                number = json.loads(line).get("quote_number") or ""
            except json.JSONDecodeError:
                continue
            if number.startswith(f"{prefix}-{yyyymm}-"):
                tail = number.rsplit("-", 1)[-1]
                if tail.isdigit():
                    highest = max(highest, int(tail))
    return highest + 1


def record_approval(quote_number: str, approver_name: str, decision: str,
                    note: str | None = None, path: str | Path | None = None) -> dict:
    """Record a human decision: approved / rejected / sent.

    The agent cannot approve its own draft — this is the only way an approval
    is ever recorded, and it always carries a person's name.
    """
    if decision not in {"approved", "rejected", "sent"}:
        raise ValueError("decision must be approved, rejected or sent")
    if not approver_name or not approver_name.strip():
        raise ValueError("an approver name is required")
    path = Path(path or DEFAULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "approval_for": quote_number,
        "decision": decision,
        "approver_name": approver_name.strip(),
        "note": note,
        "decided_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def find_approval(quote_number: str, path: str | Path | None = None) -> dict | None:
    path = Path(path or DEFAULT_PATH)
    if not path.exists():
        return None
    found = None
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("approval_for") == quote_number and rec.get("decision") in {"approved", "sent"}:
                found = rec
    return found


def write_record(draft: dict, cfg: dict, enquiry_text: str, sheet_path: str,
                 config_path: str, path: str | Path | None = None) -> dict:
    path = Path(path or DEFAULT_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    q = draft["B_quote"]
    notes = draft["D_internal_notes"]
    fingerprint = enquiry_fingerprint(enquiry_text, (q["customer"] or {}).get("name"))
    record = {
        "logged_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "enquiry_fingerprint": fingerprint,
        "enquiry_file": None,
        "enquiry_text": enquiry_text,
        "price_sheet_path": str(sheet_path),
        "price_sheet_price_count": None,
        "prices_used": [
            {
                "sku": line["sku"],
                "unit": line["unit"],
                "rate": line["rate"],
                "tax_rate": line["tax_rate"],
                "discount_percent": line["discount_percent"],
            }
            for line in q["lines"]
        ],
        "quote_number": q["quote_number"],
        "quote_date": q["date"],
        "customer": (q["customer"] or {}).get("name"),
        "status": draft["A_status"],
        "total": q["total"],
        "total_disclosed": q["total_disclosed"],
        "approver": notes["approver"],
        "escalation_reason": notes.get("escalation_reason"),
        "config_path": str(config_path),
        "config_validity_days": cfg.get("validity_days"),
        "engine": notes.get("calculation_engine"),
    }
    duplicates = find_duplicates(fingerprint, path)
    record["duplicate_of"] = [d.get("quote_number") for d in duplicates][:5]
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record
