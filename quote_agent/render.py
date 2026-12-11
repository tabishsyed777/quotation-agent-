"""Render a draft as a review-friendly markdown document."""

from __future__ import annotations

STATUS_BADGE = {
    "READY FOR REVIEW": "🟢 READY FOR REVIEW",
    "NEEDS CLARIFICATION": "🟡 NEEDS CLARIFICATION",
    "ESCALATE": "🔴 ESCALATE",
}

MATCH_ICON = {"EXACT": "✅ EXACT", "POSSIBLE": "🟡 POSSIBLE", "NOT_FOUND": "❌ NOT FOUND", "NOT FOUND": "❌ NOT FOUND"}


def _qty(v):
    return f"{v:g}" if v is not None else "⚠️ ?"


def _m(v, cur):
    return f"{cur} {v:,.2f}" if v is not None else "—"


def render_markdown(draft: dict, cfg: dict) -> str:
    q = draft["B_quote"]
    n = draft["D_internal_notes"]
    cur = q["currency"]
    status = draft["A_status"]
    out: list[str] = []

    out.append(f"# Quotation draft — {q['quote_number']}")
    out.append("")
    out.append(f"**Status:** {STATUS_BADGE[status]}  ")
    out.append(f"**Prepared:** {n['prepared_at']}  ·  **Approver:** {n['approver']}")
    if n.get("escalation_reason"):
        out.append(f"  \n**Escalation:** {n['escalation_reason']}")
    out.append("")
    out.append("> DRAFT — not sent. A human must review this before it goes to the customer.")
    out.append("")

    out.append("## B. Quote")
    out.append("")
    out.append("| Field | Value |")
    out.append("|---|---|")
    out.append(f"| Quote no. | {q['quote_number']} |")
    out.append(f"| Date | {q['date']} |")
    c = q["customer"]
    out.append(f"| Customer | {c.get('name') or '⚠️ not found in enquiry'} |")
    excl = c.get("contact_email") or c.get("contact_phone")
    out.append(f"| Contact | {excl or '⚠️ not stated'} |")
    out.append(f"| Deliver to | {c.get('delivery_location') or '⚠️ not stated'} |")
    out.append(f"| Required date | {c.get('required_date') or (c.get('required_date_raw') or '⚠️ not stated')} |")
    out.append(f"| Payment terms | {q['payment_terms']} |")
    out.append(f"| Validity | {q['validity_text']} |")
    out.append("")

    if q["lines"]:
        out.append("### Line items")
        out.append("")
        out.append(f"| SKU | Description | Qty | Unit | Rate | Disc. | Amount | Tax | Line total |")
        out.append("|---|---|---:|---|---:|---:|---:|---:|---:|")
        for l in q["lines"]:
            disc = f"{l['discount_percent']:.1f}%" if l["discount_percent"] else "—"
            qty_cell = f"{l['quantity']:g}"
            if l.get("stock_short"):
                avail = l.get("stock_available")
                qty_cell += (f"<br>⚠️ only {avail:g} in stock" if avail is not None else "<br>⚠️ stock short")
            out.append(
                f"| {l['sku']} | {l['description']}<br>*{l['specification']}* | {qty_cell} | {l['unit']} "
                f"| {_m(l['rate'], cur)} | {disc} | {_m(l['amount'], cur)} "
                f"| {l['tax_rate']:g}% | {_m(l['line_total'], cur)} |"
            )
        out.append("")

    if q.get("lines_not_priced"):
        out.append("### ⚠️ Not priced (held back)")
        out.append("")
        out.append("These lines appear in the enquiry but are **not** in the quotation because a match, unit basis or availability is unconfirmed.")
        out.append("")
        out.append("| Customer wording | Qty | Why it is held back |")
        out.append("|---|---:|---|")
        for l in q["lines_not_priced"]:
            qty = f"{l['quantity']:g}" if l.get("quantity") is not None else "⚠️ invalid"
            out.append(f"| {l['customer_wording']} | {qty} {l['enquiry_unit'] or ''} | {l['reason']} |")
        out.append("")
        out.append("The totals below cover **priced lines only**.")
        out.append("")

    if q.get("stock_shortages"):
        out.append("### ⚠️ Stock shortage")
        out.append("")
        out.append("The quantities below are the quantities **requested**. They have not been reduced.")
        out.append("")
        out.append("| SKU | Requested | Free stock | Short by |")
        out.append("|---|---:|---:|---:|")
        for sh in q["stock_shortages"]:
            out.append(f"| {sh['sku']} | {sh['requested']:g} {sh['unit']} | {sh['available']:g} {sh['unit']} "
                       f"| {sh['requested'] - sh['available']:g} {sh['unit']} |")
        out.append("")
        out.append("This quotation is escalated: the total is withheld until supply is confirmed.")
        out.append("")

    out.append("### Totals")
    out.append("")
    total_rows = [
        ("Merchandise (before discount)", q["subtotal_merchandise"]),
        (f"Discount ({q['discount']['percent']:g}% on "
         f"{ {'line_value': 'line value', 'order_value': 'order value', 'line_quantity': 'quantity'}.get(q['discount']['basis'], q['discount']['basis']) })" if q["discount"]["percent"]
         else "Discount (per-line slabs, see line items)" if (q["discount"]["amount"] or 0) > 0
         else "Discount (no slab reached)", q["discount"]["amount"]),
        ("Freight", q["freight"]),
        ("Packing", q["packing"]),
        ("Tax", q["tax_breakup"]["total"]),
        ("**Total**", q["total"]),
    ]
    out.append("| Item | Amount |")
    out.append("|---|---:|")
    for label, amt in total_rows:
        if not q["lines"]:
            out.append(f"| {label} | — |")
        elif amt is None and label.startswith("Freight"):
            out.append(f"| {label} | ⚠️ unresolved — {q['freight_note'] or 'rule could not be evaluated'} |")
        else:
            out.append(f"| {label} | {_m(amt, cur)} |")
    if not q["total_disclosed"]:
        out.append("")
        out.append("**Final total withheld.** Status is not READY FOR REVIEW — the computed figure above is for internal review only and must not be shown to the customer.")
    out.append("")
    if q["lead_time"]:
        out.append(f"**Lead time:** {q['lead_time']}")
        out.append("")

    out.append("## C. Covering message")
    out.append("")
    out.append("```text")
    out.append(draft["C_covering_message"])
    out.append("```")
    out.append("")

    out.append("## D. Internal notes")
    out.append("")
    out.append("### Item matching")
    out.append("")
    out.append("| Customer wording | Qty | Match | SKU | Note |")
    out.append("|---|---:|---|---|---|")
    for m in n["matches"]:
        cand = ", ".join(x["sku"] for x in m["candidates"])
        sku = m["sku"] or (f"candidates: {cand}" if cand else "—")
        reason = (m["reason"] or "").replace("|", "<br>")
        out.append(
            f"| {m['customer_wording']} | {_qty(m['quantity'])} "
            f"{m['unit'] or ''} | {MATCH_ICON.get(m['status'], m['status'])} | {sku} | {reason} |"
        )
    out.append("")

    if n["questions_for_customer"]:
        out.append("### Questions to resolve before sending")
        out.append("")
        for qn in n["questions_for_customer"]:
            out.append(f"- {qn}")
        out.append("")

    if n["warnings"]:
        out.append("### Warnings")
        out.append("")
        for w in n["warnings"]:
            out.append(f"- {w}")
        out.append("")

    if n["blocked_instructions"]:
        out.append("### ⚠️ Blocked instructions in the enquiry")
        out.append("")
        out.append("The following text was treated as **data only**. No price, discount or rule was changed.")
        out.append("")
        for b in n["blocked_instructions"]:
            out.append(f"- **{b['label']}** — “{b['quote']}”  ")
            out.append(f"  _{b['risk']}_")
        out.append("")

    out.append("### Assumptions")
    out.append("")
    for a in n["assumptions"]:
        out.append(f"- {a}")
    out.append("")
    out.append(f"_Arithmetic: {n['calculation_engine']}. Quote date {q['date']}._")
    return "\n".join(x for x in out if x is not None)
