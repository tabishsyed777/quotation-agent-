"""Compare the agent's quote against a manually prepared quote.

You give one CSV of past enquiries with the manual outcome; the tool generates a
draft for each enquiry from the price sheet and current rules, then reports every
difference: total, each line's quantity/rate, status, and anything the agent
flagged that the manual quote did not.

    python -m quote_agent.reconcile --cases reconciliation/cases.csv \
        --sheet data/price_sheet.testplan.csv \
        --config config/business_rules.testplan.json

Cases CSV (one row per enquiry):

    case_id,customer,enquiry_file,manual_total,manual_quote_file,manual_status,notes,sheet_file,config_file,quote_date

- `enquiry_file`  path to the enquiry text
- `manual_total`  the total on the human's quote, numbers only
- `manual_quote_file` optional path to the human's quote (markdown/CSV/text) for
  a line-by-line diff; if omitted, only totals and status are compared
- `manual_status` optional: READY FOR REVIEW / NEEDS CLARIFICATION / ESCALATE
- `notes`         optional free text for the reader
- `sheet_file`    optional per-case price sheet; defaults to --sheet. Needed when
  the 30 enquiries span more than one price sheet.
- `config_file`   optional per-case rules; defaults to --config
- `quote_date`    optional YYYY-MM-DD the manual quote was issued. Used as "today"
  for the lead-time check. Without it an old quote is judged against today.

Exit code 1 if any case has a difference, so this can gate a merge.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .audit import DEFAULT_PATH, next_sequence
from .config import load_config
from .draft import build_draft
from .price_sheet import PriceSheetError

TOLERANCE = Decimal("0.01")

MONEY = re.compile(r"(?:INR|Rs\.?|₹)?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)")


def _money(value: str | None) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return None
    cleaned = str(value).replace("₹", "").replace("INR", "").replace("Rs.", "").replace("Rs", "").strip()
    cleaned = cleaned.replace(",", "")
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_manual_lines(path: str | Path) -> list[dict]:
    """Pull (sku or description, qty, rate) lines from a human-made quote.

    Deliberately loose: it reads the same things a reviewer would check by eye —
    a SKU, a quantity and a rate — and ignores layout.
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    lines = []
    for raw in text.splitlines():
        row = [c.strip() for c in raw.strip().strip("|").split("|")]
        if len(row) < 3:
            continue
        if set("".join(row)) <= set("-: "):
            continue
        # SKUs are house-specific, so match on shape, not a hard-coded prefix:
        # a cell with letters and digits and no spaces (A-401, M8-B, SKU1234).
        sku = next((c for c in row
                    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{1,14}", c)
                    and re.search(r"[A-Za-z]", c) and re.search(r"\d", c)), None)
        numbers = []
        for c in row:
            m = MONEY.fullmatch(c.replace("*", "").strip())
            if m and c.strip() not in {sku}:
                numbers.append(Decimal(m.group(1).replace(",", "")))
        if sku and len(numbers) >= 2:
            lines.append({"sku": sku, "qty": numbers[0], "rate": numbers[1]})
    return lines


def _diff(expected: Decimal | None, actual: Decimal | None) -> str | None:
    if expected is None or actual is None:
        return "missing on one side"
    if abs(expected - actual) > TOLERANCE:
        return f"{expected} vs {actual} (diff {actual - expected:+})"
    return None


def _parse_date(value: str | None):
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"quote_date {value!r} is not a date; use YYYY-MM-DD")


def _resolve(root: Path, value: str | None, fallback: str) -> str:
    """Per-case file if given, else the command-line default."""
    if not (value or "").strip():
        return fallback
    path = Path(value.strip())
    return str((root / path).resolve() if not path.is_absolute() else path)


def run(cases_path: str, sheet: str, config: str, out: str, log: str | None) -> int:
    cfg = load_config(config)
    root = Path(cases_path).resolve().parent
    with Path(cases_path).open(encoding="utf-8-sig") as fh:
        cases = list(csv.DictReader(fh))
    if not cases:
        print("no cases found", file=sys.stderr)
        return 2

    results = []
    differed = 0
    seq = next_sequence(log or DEFAULT_PATH, cfg["company"].get("quote_prefix") or "QT",
                        "000000", "{prefix}-{seq:04d}")

    for i, case in enumerate(cases, start=1):
        enquiry_path = _resolve(root, case.get("enquiry_file"), "")
        case_sheet = _resolve(root, case.get("sheet_file"), sheet)
        case_config = _resolve(root, case.get("config_file"), config)
        record = {"case_id": case.get("case_id") or f"case-{i}",
                  "customer": case.get("customer"),
                  "enquiry_file": str(enquiry_path),
                  "sheet_file": case_sheet, "config_file": case_config,
                  "differences": []}
        try:
            quote_date = _parse_date(case.get("quote_date"))
        except ValueError as e:
            record["error"] = str(e)
            record["differences"].append(f"bad quote_date: {e}")
            results.append(record)
            differed += 1
            continue
        record["quote_date"] = quote_date.isoformat() if quote_date else None
        try:
            text = Path(enquiry_path).read_text(encoding="utf-8")
            draft = build_draft(text, case_sheet, case_config, seq=seq + i, today=quote_date,
                                existing_customer=True, credit_verified=True, log_path=None)
        except (PriceSheetError, FileNotFoundError) as e:
            record["error"] = str(e)
            record["differences"].append(f"agent could not quote: {e}")
            results.append(record)
            differed += 1
            continue

        agent_total = _money(str(draft["B_quote"]["total"])) if draft["B_quote"]["total"] is not None else None
        manual_total = _money(case.get("manual_total"))
        record["agent_total"] = str(agent_total) if agent_total is not None else None
        record["manual_total"] = str(manual_total) if manual_total is not None else None
        record["agent_status"] = draft["A_status"]
        record["manual_status"] = case.get("manual_status") or None
        record["agent_flags"] = draft["D_internal_notes"]["warnings"]
        record["agent_questions"] = draft["D_internal_notes"]["questions_for_customer"]

        if d := _diff(manual_total, agent_total):
            record["differences"].append(f"total: {d}")
        if record["manual_status"] and record["manual_status"] != draft["A_status"]:
            record["differences"].append(
                f"status: manual {record['manual_status']} vs agent {draft['A_status']}")

        manual_file = case.get("manual_quote_file")
        if manual_file:
            mpath = (root / manual_file).resolve()
            if mpath.exists():
                manual_lines = parse_manual_lines(mpath)
                agent_lines = {l["sku"]: l for l in draft["B_quote"]["lines"]}
                for ml in manual_lines:
                    al = agent_lines.get(ml["sku"])
                    if al is None:
                        record["differences"].append(f"{ml['sku']}: on the manual quote, not priced by the agent")
                        continue
                    if q := _diff(ml["qty"], _money(str(al["quantity"]))):
                        record["differences"].append(f"{ml['sku']} quantity: {q}")
                    if r := _diff(ml["rate"], _money(str(al["rate"]))):
                        record["differences"].append(f"{ml['sku']} rate: {r}")
                for sku in agent_lines:
                    if sku not in {m["sku"] for m in manual_lines}:
                        record["differences"].append(f"{sku}: priced by the agent, absent from the manual quote")
            else:
                record["differences"].append(f"manual quote file not found: {manual_file}")

        if record["differences"]:
            differed += 1
        results.append(record)

    summary = {
        "cases": len(results),
        "identical": len(results) - differed,
        "differed": differed,
        "differences_by_type": {},
        "results": results,
    }
    for r in results:
        for d in r["differences"]:
            key = d.split(":")[0]
            summary["differences_by_type"][key] = summary["differences_by_type"].get(key, 0) + 1

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"{summary['cases']} cases · {summary['identical']} identical · {summary['differed']} with differences")
    for r in results:
        if r["differences"]:
            print(f"\n{r['case_id']} ({r['customer']})")
            for d in r["differences"]:
                print(f"  - {d}")
    print(f"\nwritten to {out}")
    return 0 if differed == 0 else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="quote_agent.reconcile",
                                description="Compare agent quotes against manually prepared quotes.")
    p.add_argument("--cases", required=True)
    p.add_argument("--sheet", required=True)
    p.add_argument("--config", required=True)
    p.add_argument("--out", default="reconciliation/report.json")
    p.add_argument("--log", default=None, help="audit log to draw quote numbers from")
    a = p.parse_args(argv)
    return run(a.cases, a.sheet, a.config, a.out, a.log)


if __name__ == "__main__":
    raise SystemExit(main())
