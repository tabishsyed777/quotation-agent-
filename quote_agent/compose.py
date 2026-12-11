"""Covering-message composition.

Template-driven so the customer-facing words never depend on the model's
arithmetic. Each language has a small, reviewable template set. Unsupported
languages fall back to English plus a note that translation is required.
"""

from __future__ import annotations

TEMPLATES = {
    "en": {
        "greeting_named": "Dear {name},",
        "greeting_generic": "Hello,",
        "opening": "Thank you for your enquiry. Please find our quotation {quote_no} below",
        "status_ready": " for your review.",
        "status_clarify": ". Before we can finalise it, we need a little more information:",
        "status_escalate": ". The commercial terms in this enquiry need internal approval before we can confirm, so treat the figures as indicative until we revert.",
        "line": "  • {qty} {unit} × {desc} — {rate} per {unit_price_basis}",
        "closing_total": "Estimated order value: {total} (inclusive of tax) as per the attached draft.",
        "no_total": "We have deliberately not stated a final total yet.",
        "payment": "Payment terms: {terms}.",
        "validity": "This quotation is valid until {validity}.",
        "lead": "Lead time: {lead}.",
        "signoff": "Warm regards,",
    },
    "hi": {
        "greeting_named": "आदरणीय {name},",
        "greeting_generic": "नमस्ते,",
        "opening": "आपकी पूछताछ के लिए धन्यवाद। हमारा कोटेशन {quote_no} नीचे दिया गया है",
        "status_ready": " — कृपया इसे देखें।",
        "status_clarify": "। अंतिम कोटेशन देने से पहले हमें कुछ जानकारी चाहिए:",
        "status_escalate": "। इस पूछताछ की वाणिज्यिक शर्तों के लिए आंतरिक स्वीकृति आवश्यक है, इसलिए पुष्टि होने तक दिए गए आँकड़े सांकेतिक मानें।",
        "line": "  • {qty} {unit} × {desc} — {rate} प्रति {unit_price_basis}",
        "closing_total": "अनुमानित ऑर्डर मूल्य: {total} (कर सहित), संलग्न ड्राफ्ट के अनुसार।",
        "no_total": "हमने जानबूझकर अभी अंतिम कुल राशि नहीं दी है।",
        "payment": "भुगतान शर्तें: {terms}।",
        "validity": "यह कोटेशन {validity} तक मान्य है।",
        "lead": "लीड टाइम: {lead}।",
        "signoff": "सादर,",
    },
    "mr": {
        "greeting_named": "आदरणीय {name},",
        "greeting_generic": "नमस्कार,",
        "opening": "आपल्या चौकशीबद्दल धन्यवाद. आमचे कोटेशन {quote_no} खाली दिले आहे",
        "status_ready": " — कृपया ते पाहा.",
        "status_clarify": ". अंतिम कोटेशन देण्यापूर्वी आम्हाला काही माहिती हवी आहे:",
        "status_escalate": ". या चौकशीच्या व्यावसायिक अटींना अंतर्गत मंजुरी आवश्यक आहे, त्यामुळे पुष्टी होईपर्यंत आकडे सूचक समजावेत.",
        "line": "  • {qty} {unit} × {desc} — {rate} प्रति {unit_price_basis}",
        "closing_total": "अंदाजे ऑर्डर मूल्य: {total} (करासह), जोडलेल्या मसुद्यानुसार.",
        "no_total": "आम्ही मुद्दाम अजून अंतिम एकूण रक्कम दिली नाही.",
        "payment": "देयक अटी: {terms}.",
        "validity": "हे कोटेशन {validity} पर्यंत वैध आहे.",
        "lead": "लीड टाइम: {lead}.",
        "signoff": "सस्नेह,",
    },
}

# Round-trippable expectations stated in the covering message: the customer
# must be able to check exactly what was quoted.
EQUAL_JOIN = {"en": " = ", "hi": " = ", "mr": " = "}

NOTE = {
    "en": {
        "no_total_unpriced": "We have kept the total open until the points above are confirmed.",
        "held_back": "Not yet priced: {items}.",
        "shortage": "Please note we currently have part of the quantity in stock; we will confirm the supply plan before asking you to accept the final total.",
    },
    "hi": {
        "no_total_unpriced": "ऊपर दिए बिंदुओं की पुष्टि होने तक हमने कुल राशि नहीं दी है।",
        "held_back": "अभी मूल्य नहीं दिया: {items}।",
        "shortage": "कृपया ध्यान दें कि मात्रा का कुछ भाग ही स्टॉक में है; अंतिम राशि देने से पहले हम आपूर्ति की पुष्टि करेंगे।",
    },
    "mr": {
        "no_total_unpriced": "वरील मुद्दे निश्चित होईपर्यंत आम्ही एकूण रक्कम दिली नाही.",
        "held_back": "अजून किंमत दिली नाही: {items}.",
        "shortage": "कृपया लक्षात घ्या की मालाचा काही भाग साठ्यात आहे; अंतिम रक्कम देण्यापूर्वी आम्ही पुरवठा निश्चित करू.",
    },
}


def _money(v, currency):
    return f"{currency} {v:,.2f}" if v is not None else "—"


def compose_message(draft: dict, cfg: dict, company_signature: str | None = None) -> str:
    notes = draft["D_internal_notes"]
    q = draft["B_quote"]
    status = draft["A_status"]
    lang = notes.get("language", "en")
    t = TEMPLATES.get(lang)
    fallback_note = ""
    if t is None:
        t = TEMPLATES["en"]
        fallback_note = (
            f"[Internal note: covering message drafted in English; translate to '{lang}' "
            "before sending.]\n"
        )

    name = q["customer"].get("name")
    parts = [t["greeting_named"].format(name=name) if name else t["greeting_generic"]]
    parts.append("")
    opening = t["opening"].format(quote_no=q["quote_number"])
    tail = {"READY FOR REVIEW": t["status_ready"],
            "NEEDS CLARIFICATION": t["status_clarify"],
            "ESCALATE": t["status_escalate"]}[status]
    parts.append(opening + tail)

    # item summary
    if q["lines"]:
        parts.append("")
        for l in q["lines"]:
            parts.append(
                f"  • {_qty_phrase(l['quantity'], l['unit'])} × {l['description']}"
                f"{EQUAL_JOIN.get(lang, ' = ')}{_money(l['amount'], q['currency'])}"
            )
    if q.get("stock_shortages"):
        parts.append("")
        parts.append(NOTE.get(lang, NOTE["en"])["shortage"])
    if q.get("lines_not_priced"):
        parts.append("")
        def _describe(l):
            if l.get("quantity") is None:
                return f"{l['customer_wording']} (quantity not valid)"
            return f"{_qty_phrase(l['quantity'], l['enquiry_unit'])} {l['customer_wording']}"

        parts.append(NOTE.get(lang, NOTE["en"])["held_back"].format(
            items="; ".join(_describe(l) for l in q["lines_not_priced"])))

    parts.append("")
    if q["total_disclosed"]:
        parts.append(t["closing_total"].format(total=_money(q["total"], q["currency"])))
    else:
        parts.append(t["no_total"])

    if q["lead_time"]:
        parts.append(t["lead"].format(lead=q["lead_time"]))
    parts.append(t["payment"].format(terms=q["payment_terms"]))
    parts.append(t["validity"].format(validity=q["validity"]["until"]))

    questions = notes.get("questions_for_customer") or []
    if questions:
        parts.append("")
        parts.append(notes.get("clarification_lead_in") or "Could you please confirm the following?")
        for qn in questions:
            parts.append(f"  • {qn[0].upper() + qn[1:] if qn else qn}")

    parts.append("")
    parts.append(t["signoff"])
    parts.append(company_signature or cfg["company"]["name"])
    if cfg["company"].get("address"):
        parts.append(cfg["company"]["address"])

    return fallback_note + "\n".join(parts)


def _num(v):
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.2f}"


def _qty_phrase(qty, unit):
    """'6' + 'box of 25' -> '6 box of 25'; '8 boxes' stays readable."""
    q = _num(qty)
    unit = (unit or "").strip()
    if not unit:
        return q
    if unit[0].isdigit():
        return f"{q} × {unit}"
    if unit in {"box", "pack", "piece", "set", "pair", "roll"} and q != "1":
        return f"{q} {unit}s"
    return f"{q} {unit}"
