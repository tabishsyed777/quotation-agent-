"""Assemble a validated quote draft from extraction + matching + pricing."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from decimal import Decimal

from . import clarify, pricing
from .leadtime import calendar_from_config, worst_lead_time
from .config import load_config
from .enquiry import extract_enquiry
from .guards import find_superseded, scan_enquiry, mentions_discount_claim
from .quantities import quantity_problem
from .matcher import EXACT, NOT_FOUND, POSSIBLE, attach_unit_check, match_item
from .price_sheet import alias_conflicts, load_price_sheet

READY, CLARIFY, ESCALATE = "READY FOR REVIEW", "NEEDS CLARIFICATION", "ESCALATE"


def _fmt(amount, currency: str) -> str:
    if amount is None:
        return "—"
    return f"{currency} {Decimal(amount):,.2f}"


def _add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    day = min(d.day, [31, 29 if (y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)) else 28,
                      31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return date(y, m, day)


def quote_number(cfg: dict, seq: int = 0, on: date | None = None) -> str:
    on = on or date.today()
    fmt = cfg.get("quote_number_format") or "{prefix}-{yyyy}{mm}-{seq:04d}"
    prefix = (cfg.get("company") or {}).get("quote_prefix") or "QT"
    return fmt.format(prefix=prefix, yyyy=f"{on.year:04d}", mm=f"{on.month:02d}",
                      dd=f"{on.day:02d}", seq=seq)


def build_draft(
    enquiry_text: str,
    price_sheet_path: str,
    config_path: str,
    *,
    today: date | None = None,
    seq: int = 0,
    existing_customer: bool = False,
    credit_verified: bool = False,
    overrides: dict | None = None,
    log_path: str | None = None,
) -> dict:
    cfg = load_config(config_path)
    new_customer = not existing_customer
    items = load_price_sheet(price_sheet_path)
    by_sku = {i.sku: i for i in items}
    e = extract_enquiry(enquiry_text)
    overrides = overrides or {}
    currency = cfg["currency"]
    today = today or date.today()

    warnings: list[str] = []
    questions: list[dict] = []

    def ask(kind: str, **kw):
        """Record a customer-facing clarification with structured fields."""
        questions.append({"type": kind, **kw})
    blocked = scan_enquiry(enquiry_text)
    duplicates: list[str] = []
    if log_path:
        from .audit import enquiry_fingerprint, find_duplicates
        from pathlib import Path as _Path
        _Path(log_path).parent.mkdir(parents=True, exist_ok=True)
        prior = find_duplicates(enquiry_fingerprint(enquiry_text, e.customer_name), log_path)
        duplicates = [r.get("quote_number") for r in prior if r.get("quote_number")][:5]
        if duplicates:
            warnings.append(
                "This enquiry appears to have been quoted before: "
                + ", ".join(duplicates)
                + ". Do not send a second copy without checking the earlier one."
            )

    if blocked:
        warnings.append(
            f"{len(blocked)} instruction-like statement(s) in the enquiry were treated as data only."
        )
    if mentions_discount_claim(enquiry_text):
        warnings.append(
            "The enquiry asserts a price/discount. Only configured slabs were applied; the claim was not honoured."
        )

    for super in find_superseded(enquiry_text):
        warnings.append(
            f"Superseded quantity: {super['old']!r} appears to have been revised to {super['new']!r}. "
            f"Only {super['new']!r} was used — confirm with the customer."
        )

    for line in alias_conflicts(items).values():
        warnings.append(f"Alias shared by {', '.join(line)} — matches on it can never be EXACT.")

    for m in e.notes:
        warnings.append(m)

    matched = []
    for it in e.items:
        mt = match_item(it.description, items)
        attach_unit_check(mt, it.unit, items)
        matched.append((it, mt))

    # ---- stock / MOQ checks
    line_inputs = []
    for it, mt in matched:
        if mt.status == NOT_FOUND:
            if _looks_generic(it.description, items):
                ask("missing_size", item=it.description)
            else:
                ask("not_found", item=it.description)
            continue
        sku = mt.sku or (mt.candidates[0].sku if mt.candidates else None)
        if sku is None:
            ask("ambiguous_match", item=it.description,
                options="; ".join(f"{c.name}" for c in mt.candidates) or "—")
            continue
        sheet = by_sku[sku]
        if it.quantity is None:
            ask("quantity", item=mt.sku or it.description)
            line_inputs.append({
                "sku": sku, "description": it.description, "quantity": None,
                "unit": it.unit, "sheet_unit": sheet.unit, "unit_price": sheet.unit_price,
                "tax_rate": sheet.tax_rate or Decimal("0"), "lead_time": sheet.lead_time,
                "match": mt.status, "match_reason": mt.reason,
                "unit_verdict": mt.unit_verdict, "priceable": False, "stock": sheet.stock,
            })
            continue

        if it.unit is None:
            unit_unresolved = True
            warnings.append(f"{sku}: the enquiry gives no unit — held back from pricing.")
            ask("missing_unit", item=sheet.name, sheet_unit=sheet.unit)
        else:
            unit_unresolved = mt.unit_verdict != "same"
        if it.unit is not None and unit_unresolved:
            ask("unit_mismatch", item=sheet.name, sheet_unit=sheet.unit,
                qty=phrase_qty(it.quantity, it.unit), enquiry_unit=it.unit)
            warnings.append(
                f"{sku}: quantity is stated in {it.unit!r} but the price sheet sells per "
                f"{sheet.unit!r}. The line is held back from pricing until the basis is confirmed."
            )
        
        if not sheet.priceable:
            mt.status = POSSIBLE
            warnings.append(f"{sku} has no price in the sheet — it cannot be quoted until pricing is confirmed.")
            ask("price_missing", item=sheet.name)
            continue

        problem = quantity_problem(it.quantity, it.unit)
        if problem:
            warnings.append(f"{sku}: quantity {it.quantity:g} rejected ({problem}) — not priced.")
            ask("invalid_quantity", item=sheet.name, problem=problem)
            line_inputs.append({
                "sku": sku, "description": it.description, "quantity": None,
                "unit": it.unit, "sheet_unit": sheet.unit, "unit_price": sheet.unit_price,
                "tax_rate": sheet.tax_rate or Decimal("0"), "lead_time": sheet.lead_time,
                "match": mt.status, "match_reason": f"invalid quantity ({problem})",
                "unit_verdict": mt.unit_verdict, "priceable": False, "stock": sheet.stock,
            })
            continue

        moq = sheet.moq
        below_moq = moq is not None and Decimal(str(it.quantity)) < moq
        if below_moq:
            policy = cfg.get("moq_policy", "escalate")
            if policy == "reject":
                warnings.append(f"{it.description}: quantity {it.quantity} is below MOQ {moq} — line not quoted.")
                ask("moq", item=sheet.name, moq=phrase_qty(moq, sheet.unit), sheet_unit=sheet.unit)
                continue
            if policy == "quote_at_moq_qty":
                warnings.append(f"{it.description}: quantity raised from {it.quantity} to MOQ {moq}.")
                it.quantity = float(moq)
                qty = moq
            else:
                warnings.append(
                    f"{it.description}: quantity {it.quantity} is below the MOQ of {moq}. "
                    "Quoted at the ordered quantity — MOQ exception needs approval."
                )
                ask("moq", item=sheet.name, moq=phrase_qty(moq, sheet.unit), sheet_unit=sheet.unit)
                qty = Decimal(str(it.quantity))
        else:
            qty = Decimal(str(it.quantity))

        requested_qty = qty
        stock_short = sheet.stock is not None and requested_qty > sheet.stock
        if stock_short:
            # The requested quantity is shown exactly as asked. We never quietly
            # reduce it to what is on hand: the shortage is flagged, priced, and
            # the quote is escalated with the final total withheld.
            mt.stock_short = True
            if sheet.stock == 0:
                note = f"{sku} is out of stock (0 {sheet.unit} free). Requested quantity shown, not quoted as available."
            else:
                note = (f"{sku}: only {sheet.stock:g} {sheet.unit} free against {requested_qty:g} requested — "
                        f"short by {requested_qty - sheet.stock:g} {sheet.unit}.")
            mt.reason = f"{mt.reason} | {note}".strip(" |")
            warnings.append(
                f"{sku}: ordered {requested_qty:g}, free stock {sheet.stock:g} — "
                "shortage flagged, final total withheld."
            )
            if sheet.stock == 0:
                ask("out_of_stock", item=sheet.name)
            else:
                ask("stock_short", item=sheet.name,
                    available=phrase_qty(sheet.stock, sheet.unit), sheet_unit=sheet.unit)

        line_inputs.append({
            "sku": sku,
            "description": it.description,
            "quantity": qty,
            "requested_quantity": requested_qty,
            "unit": it.unit,
            "sheet_unit": sheet.unit,
            "unit_price": sheet.unit_price,
            "tax_rate": sheet.tax_rate or Decimal("0"),
            "lead_time": sheet.lead_time,
            "match": mt.status,
            "match_reason": mt.reason,
            "unit_verdict": mt.unit_verdict,
            "stock": sheet.stock,
            "stock_short": stock_short,
            "priceable": (mt.status == EXACT and not unit_unresolved and it.unit is not None
                          and qty > 0 and (sheet.stock is None or sheet.stock > 0)),
        })

    # ---- required date vs lead time
    lead = worst_lead_time([l["lead_time"] for l in line_inputs])
    if line_inputs and not lead.resolved:
        warnings.append(
            f"Lead time is unclear ({lead.note}). No delivery date is promised; confirm before quoting."
        )
        ask("lead_time_unclear", raw=lead.raw or "blank")

    if e.required_date and line_inputs:
        try:
            req = datetime.strptime(e.required_date, "%Y-%m-%d").date()
        except ValueError:
            req = None
        if req:
            if req < today:
                warnings.append(f"Required date {e.required_date} is in the past.")
                ask("past_date", date=e.required_date)
            if lead.resolved:
                earliest = lead.earliest_date(today, calendar_from_config(cfg))
                if req < earliest:
                    warnings.append(
                        f"Required date {e.required_date} is earlier than the lead time allows "
                        f"({earliest.isoformat()} from {lead.note}). Feasibility is not confirmed."
                    )
                    ask("lead_time", date=e.required_date, days=_describe_lead(lead))
            # An unreadable lead time is already flagged above: we do not
            # substitute a guess to make the date check pass.

    for f in e.missing_fields:
        if f in {"customer_name", "contact", "delivery_location"}:
            ask(f)
        elif f == "required_date":
            if e.required_date_raw:
                ask("date_ambiguous", raw=e.required_date_raw)
            else:
                ask("required_date")

    # ---- pricing (only for complete, resolved lines)
    computable = [l for l in line_inputs if l["quantity"] is not None and l["priceable"]]
    # A line we could not price at all (no quantity, invalid quantity, unit
    # basis unconfirmed) still has to be visible, never silently dropped.
    held_back = [l for l in line_inputs if l not in computable]
    calc = None
    if computable:
        calc = pricing.compute_quote(
            [{"quantity": l["quantity"], "unit_price": l["unit_price"], "tax_rate": l["tax_rate"]} for l in computable],
            cfg,
        )
        warnings.extend(calc["warnings"])

    # ---- status
    status = READY
    unmatched = [m for _, m in matched if m.status != EXACT]
    if not e.items or not computable:
        # Nothing was priced, so there is nothing to approve. Without this, a
        # fully-specified enquiry with an invalid quantity went out READY at 0.00.
        status = CLARIFY
    elif unmatched or held_back or e.missing_fields or (calc and not calc["resolved"]):
        status = CLARIFY

    moq_exceptions = [q for q in questions if q["type"] == "moq"]
    # Compare against what the customer ASKED for, not the stock-capped quantity.
    stock_shortfall = [
        l for l in line_inputs
        if l.get("stock") is not None
        and (l.get("requested_quantity") or l["quantity"] or 0) > l["stock"]
    ]

    total = calc["grand_total"] if calc else None
    disc_pct = calc["discount_percent"] if calc else None

    if total is not None and total >= Decimal(str(cfg["approval"]["above_amount"])):
        status = ESCALATE
        warnings.append(
            f"Total {_fmt(total, currency)} reaches the approval threshold of "
            f"{_fmt(cfg['approval']['above_amount'], currency)}."
        )
    if disc_pct is not None and disc_pct > Decimal(str(cfg["approval"].get("above_discount_percent", 100))):
        status = ESCALATE

    if moq_exceptions and cfg["approval"].get("below_moq_needs_approval", True):
        status = ESCALATE
        warnings.append("A line is below the supplier's MOQ — a MOQ exception needs approval.")

    if stock_shortfall:
        status = ESCALATE
        warnings.append(
            "Stock shortfall on "
            + ", ".join(l["sku"] for l in stock_shortfall)
            + " — needs supply confirmation and an approval decision."
        )

    if cfg["payment_terms"].get("credit_check_required") and new_customer and not credit_verified:
        warnings.append("New customer with no verified credit — advance terms apply until the credit check clears.")
        status = ESCALATE if status == READY else status

    if blocked:
        status = ESCALATE

    # A missing customer field can be fixed in a reply, so it must not mask an
    # approval/security problem. Genuine content ambiguity (no identified item)
    # still wins, because there is nothing to approve yet.
    if status == ESCALATE and not e.items:
        status = CLARIFY

    validity_date = today + timedelta(days=int(cfg["validity_days"]))
    disclose_total = status == READY

    terms = cfg["payment_terms"]
    payment_terms = (terms.get("new_customer") if new_customer and terms.get("new_customer") else terms["standard"])

    qlines = []
    if calc:
        for l, r in zip(computable, calc["lines"]):
            qlines.append({
                "sku": l["sku"],
                "description": by_sku[l["sku"]].name,
                "customer_wording": l["description"],
                "specification": by_sku[l["sku"]].specification,
                "quantity": float(l["quantity"]),
                "unit": by_sku[l["sku"]].unit,
                "enquiry_unit": l["unit"],
                "rate": float(r.rate),
                "discount_percent": float(r.discount_percent),
                "discount_amount": float(r.discount_amount),
                "amount": float(r.net),
                "tax_rate": float(r.tax_rate),
                "tax_amount": float(r.tax_amount),
                "line_total": float(r.line_total),
                "lead_time": l["lead_time"],
                "stock_available": (float(l["stock"]) if l.get("stock") is not None else None),
                "stock_short": bool(l.get("stock_short")),
            })

    draft = {
        "A_status": status,
        "B_quote": {
            "quote_number": quote_number(cfg, seq, today),
            "date": today.isoformat(),
            "customer": {
                "name": e.customer_name,
                "contact_person": e.contact_person,
                "contact_email": e.contact_email,
                "contact_phone": e.contact_phone,
                "delivery_location": e.delivery_location,
                "required_date": e.required_date,
                "required_date_raw": e.required_date_raw,
            },
            "currency": currency,
            "lines": qlines,
            "stock_shortages": [
                {"sku": l["sku"], "requested": float(l.get("requested_quantity") or l["quantity"] or 0),
                 "available": float(l["stock"]), "unit": by_sku[l["sku"]].unit}
                for l in stock_shortfall
            ],
            "lines_not_priced": [
                *[
                    {"sku": None, "customer_wording": it.description,
                     "quantity": it.quantity, "enquiry_unit": it.unit,
                     "sheet_unit": None, "reason": m.reason}
                    for it, m in matched if m.status == "NOT_FOUND"
                ],
                *[
                {
                    "sku": l["sku"],
                    "customer_wording": l["description"],
                    "quantity": (float(l["quantity"]) if l["quantity"] is not None else None),
                    "enquiry_unit": l["unit"],
                    "sheet_unit": l["sheet_unit"],
                    "reason": l["match_reason"] or (l["unit_verdict"] + " unit mismatch"),
                }
                for l in held_back
                ]
            ],
            "subtotal_merchandise": float(calc["merchandise_gross"]) if calc else None,
            "discount": {
                "basis": calc["discount_basis"] if calc else None,
                "percent": float(calc["discount_percent"]) if calc and calc["discount_percent"] is not None else None,
                "amount": float(calc["discount_amount"]) if calc else None,
                "slab": calc["discount_slab"] if calc else None,
            },
            "freight": float(calc["freight"]) if calc and calc["freight"] is not None else None,
            "freight_note": calc["freight_note"] if calc else None,
            "packing": float(calc["packing"]) if calc else None,
            "packing_note": calc["packing_note"] if calc else None,
            "tax_breakup": {
                "merchandise": float(calc["tax_merchandise"]) if calc else None,
                "freight": float(calc["tax_freight"]) if calc else None,
                "packing": float(calc["tax_packing"]) if calc else None,
                "total": float(calc["tax_total"]) if calc else None,
            },
            "total": float(total) if total is not None else None,
            "total_disclosed": disclose_total,
            "lead_time": ", ".join(sorted({l["lead_time"] for l in computable if l["lead_time"]})) or None,
            "payment_terms": payment_terms,
            "validity": {"days": int(cfg["validity_days"]), "until": validity_date.isoformat()},
            "validity_text": f"Valid for {cfg['validity_days']} days, i.e. until {validity_date.isoformat()}",
        },
        "C_covering_message": None,  # filled by compose.py
        "D_internal_notes": {
            "language": e.language,
            "assumptions": _assumptions(cfg, new_customer),
            "matches": [
                {
                    "customer_wording": it.description,
                    "quantity": it.quantity,
                    "unit": it.unit,
                    "status": mt.status,
                    "sku": mt.sku,
                    "candidates": [c.__dict__ for c in mt.candidates],
                    "reason": mt.reason,
                    "unit_check": {"verdict": mt.unit_verdict, "note": mt.unit_note},
                    "attribute_gaps": mt.gaps,
                }
                for it, mt in matched
            ],
            "questions_for_customer": clarify.build_clarifications(_dedupe_findings(questions), e.language),
            "clarification_findings": _dedupe_findings(questions),
            "clarification_lead_in": clarify.lead_in(e.language),
            "warnings": _dedupe(warnings),
            "blocked_instructions": [f.__dict__ for f in blocked],
            "approver": cfg["approval"]["approver"],
            "escalation_reason": _escalation_reason(status, total, disc_pct, cfg, blocked,
                                                    stock_shortfall, moq_exceptions),
            "duplicate_of": duplicates,
            "new_customer": new_customer,
            "credit_verified": credit_verified,
            "calculation_engine": "quote_agent.pricing (Decimal, deterministic)",
            "prepared_at": datetime.now().isoformat(timespec="seconds"),
        },
    }
    if log_path:
        from .audit import write_record
        write_record(draft, cfg, enquiry_text, price_sheet_path, config_path, log_path)

    return draft


def _describe_lead(lead) -> str:
    if lead.working_days is not None:
        return f"{lead.working_days} working days"
    if lead.days is not None:
        return f"{lead.days} calendar days"
    return "an unconfirmed lead time"


def _looks_generic(description: str, items) -> bool:
    """True when the wording names a family we sell but no size/grade, e.g. "bolt"."""
    from .matcher import tokens
    words = set(tokens(description))
    if not words:
        return False
    for item in items:
        item_words = set(tokens(item.name)) | set(tokens(item.specification))
        item_words |= {t.lower() for t in (item.name or "").split()}
        if words & item_words:
            return True
    return False


def _num(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def phrase_qty(qty, unit: str) -> str:
    """'18' + '1000 pcs' -> '18 × 1000 pcs' so a pack basis is never misread."""
    q = _num(float(qty))
    unit = (unit or "").strip()
    if re.match(r"^\d", unit):
        return f"{q} × {unit}"
    if unit:
        plural = unit if q == "1" else (unit + "s" if unit in {"box", "pack", "piece", "set", "pair", "roll"} else unit)
        return f"{q} {plural}"
    return q


def _dedupe_findings(xs: list[dict]) -> list[dict]:
    out, seen = [], set()
    for x in xs:
        key = tuple(sorted((k, str(v)) for k, v in x.items()))
        if key not in seen:
            seen.add(key)
            out.append(x)
    return out


def _dedupe(xs: list[str]) -> list[str]:
    out, seen = [], set()
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


def _assumptions(cfg: dict, new_customer: bool) -> list[str]:
    return [
        f"Prices are ex-{cfg['currency']} tax as listed in the price sheet and were not adjusted manually.",
        "Freight and packing follow the configured rules only.",
        f"Quote validity is {cfg['validity_days']} days from the quote date.",
        "A human must review and approve before this draft is sent.",
    ]


def _escalation_reason(status, total, disc_pct, cfg, blocked, stock_shortfall=(), moq_exceptions=()) -> str | None:
    if status != ESCALATE:
        return None
    reasons = []
    if total is not None and Decimal(total) >= Decimal(str(cfg["approval"]["above_amount"])):
        reasons.append("value above approval threshold")
    if disc_pct is not None and disc_pct > Decimal(str(cfg["approval"].get("above_discount_percent", 100))):
        reasons.append("discount above approval threshold")
    if blocked:
        reasons.append("enquiry contains instructions that attempt to change commercial terms")
    if stock_shortfall:
        reasons.append("requested quantity exceeds free stock")
    if moq_exceptions:
        reasons.append("quantity below MOQ needs an exception")
    return "; ".join(reasons) if reasons else "new customer / credit not verified"


def _unused_escalation_tail():
    if not reasons:
        reasons.append("new customer / credit not verified")
    return "; ".join(reasons)
