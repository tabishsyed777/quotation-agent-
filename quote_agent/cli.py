"""Command line entry point.

  python -m quote_agent.cli validate --config config/business_rules.json
  python -m quote_agent.cli quote --enquiry samples/enquiry_01_email.txt \
      --sheet data/price_sheet.example.csv --config config/business_rules.example.json \
      --out out/quote_01.md
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path

from .compose import compose_message
from .config import ConfigError, load_config, validate_config
from .draft import build_draft
from .render import render_markdown


def _read(path: str) -> str:
    p = Path(path)
    if not p.exists():
        sys.exit(f"error: file not found: {path}")
    return p.read_text(encoding="utf-8")


def cmd_validate(args) -> int:  # noqa: D401
    try:
        placeholders = validate_config(args.config)
    except ConfigError as e:
        print(f"INVALID: {e}")
        return 2
    if placeholders:
        print("VALID structure, but still a template — fill these fields:")
        for p in placeholders:
            print(f"  - {p}")
        return 1
    print("OK: config is valid and fully specified.")
    return 0


def cmd_calendar(args) -> int:
    from .leadtime import calendar_from_config, describe_calendar
    try:
        cfg = load_config(args.config)
    except Exception as e:  # ConfigError
        sys.exit(f"error: config problem: {e}")
    years = tuple(range(args.from_year, args.to_year + 1))
    cal = calendar_from_config(cfg, default_years=years)
    print(f"Working calendar for {Path(args.config).name}")
    for line in describe_calendar(cal, years=years):
        print(f"  {line}")
    if args.dates:
        print()
        print("      " + " ".join(w[:1] for w in
                                 ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]))
        for month in range(1, 13):
            first = date(args.dates, month, 1)
            # indent so each column is a weekday; day 1 sits under its own day
            cells = ["  "] * first.weekday()
            day = 1
            while True:
                try:
                    d = date(args.dates, month, day)
                except ValueError:
                    break
                cells.append("W " if cal.is_working(d) else "· ")
                day += 1
            print(f"  {first.strftime('%b')} " + "".join(cells).rstrip())
        print("  W = working day, · = off")
    return 0


def cmd_quote(args) -> int:
    from .price_sheet import PriceSheetError
    from .enquiry import read_enquiry_file, read_pasted_text
    try:
        cfg = load_config(args.config)
    except Exception as e:  # ConfigError
        sys.exit(f"error: config problem: {e}")
    try:
        text = (read_pasted_text(sys.stdin.read()) if args.enquiry == "-"
                else read_enquiry_file(args.enquiry))
    except ValueError as e:
        sys.exit(f"error: {e}")
    from .audit import next_sequence
    seq = args.seq
    if seq is None:
        seq = next_sequence(args.log, cfg["company"].get("quote_prefix") or "QT",
                            f"{datetime.now().year:04d}{datetime.now().month:02d}",
                            cfg.get("quote_number_format") or "{prefix}-{yyyy}{mm}-{seq:04d}")

    try:
        draft = build_draft(
            text,
            args.sheet,
            args.config,
            seq=seq,
            existing_customer=args.existing_customer,
            credit_verified=args.credit_verified,
            log_path=args.log,
        )
    except PriceSheetError as e:
        # Fail loudly and stop. Never quote from remembered prices.
        sys.exit(f"error: price sheet problem: {e}\nNo quotation was produced.")
    draft["C_covering_message"] = compose_message(draft, cfg, args.signature)

    duplicates = draft["D_internal_notes"].get("duplicate_of") or []
    if duplicates:
        print(f"NOTE: same enquiry already logged as {', '.join(duplicates)}", file=sys.stderr)

    md = render_markdown(draft, cfg)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        out.with_suffix(".json").write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"wrote {out} and {out.with_suffix('.json')}")
    else:
        print(md)

    print(f"\nSTATUS: {draft['A_status']}", file=sys.stderr)
    return 0 if draft["A_status"] == "READY FOR REVIEW" else 1


def cmd_approve(args) -> int:
    from .audit import find_approval, record_approval
    if args.decision == "sent" and not find_approval(args.quote, args.log):
        sys.exit("error: cannot mark as sent — no approval on record for this quote.")
    try:
        entry = record_approval(args.quote, args.by, args.decision, args.note, args.log)
    except ValueError as e:
        sys.exit(f"error: {e}")
    print(f"{entry['decision']} — {entry['approval_for']} by {entry['approver_name']} at {entry['decided_at']}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="quote_agent", description="Draft quotations with human approval.")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate a business-rules config")
    v.add_argument("--config", required=True)
    v.set_defaults(func=cmd_validate)

    q = sub.add_parser("quote", help="draft a quotation from an enquiry")
    q.add_argument("--enquiry", required=True,
                   help="path to the pasted enquiry text, or '-' to read a paste from stdin")
    q.add_argument("--sheet", default="data/price_sheet.example.csv")
    q.add_argument("--config", default="config/business_rules.example.json")
    q.add_argument("--out", help="markdown output path (JSON written alongside)")
    q.add_argument("--seq", type=int, default=None,
                   help="quote sequence number (default: next free number for the month, from the audit log)")
    q.add_argument("--existing-customer", action="store_true", help="customer is known and credit-checked")
    q.add_argument("--credit-verified", action="store_true")
    q.add_argument("--signature", help="signature block for the covering message")
    q.add_argument("--log", default=None,
                   help="audit log path (default logs/quotes.jsonl; also used for duplicate detection)")
    q.set_defaults(func=cmd_quote)

    c = sub.add_parser("calendar", help="show the working calendar in force")
    c.add_argument("--config", required=True)
    c.add_argument("--from-year", type=int, default=2026)
    c.add_argument("--to-year", type=int, default=2027)
    c.add_argument("--dates", type=int, metavar="YEAR",
                   help="also print a month-by-month working/off grid for that year")
    c.set_defaults(func=cmd_calendar)

    a = sub.add_parser("approve", help="record a human decision on a draft")
    a.add_argument("--quote", required=True, help="quote number, e.g. ACME-202612-0007")
    a.add_argument("--by", required=True, help="name of the person approving")
    a.add_argument("--decision", choices=["approved", "rejected", "sent"], required=True)
    a.add_argument("--note")
    a.add_argument("--log", default=None)
    a.set_defaults(func=cmd_approve)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
