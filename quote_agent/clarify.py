"""Customer-facing clarification questions.

Questions are built from typed findings, never from internal reasoning text,
so the covering message never carries SKU codes, stock figures of other
orders, or English internal notes into a non-English email.
"""

from __future__ import annotations

# type -> per-language template
TEMPLATES: dict[str, dict[str, str]] = {
    "customer_name": {
        "en": "the registered name to address the quotation to",
        "hi": "कोटेशन किस नाम पर बनाया जाए",
        "mr": "कोटेशन कोणाच्या नावावर करायचे ते",
    },
    "contact": {
        "en": "a contact email or phone number for the quotation",
        "hi": "कोटेशन भेजने के लिए ईमेल या फोन नंबर",
        "mr": "कोटेशन पाठवण्यासाठी ईमेल किंवा फोन क्रमांक",
    },
    "delivery_location": {
        "en": "the delivery address and pincode",
        "hi": "डिलीवरी का पता और पिन कोड",
        "mr": "डिलिव्हरीचा पत्ता आणि पिन कोड",
    },
    "required_date": {
        "en": "the date you need the goods by",
        "hi": "माल किस तारीख तक चाहिए",
        "mr": "माल कोणत्या तारखेपर्यंत हवा आहे",
    },
    "quantity": {
        "en": "the quantity required for {item}",
        "hi": "{item} की आवश्यक मात्रा",
        "mr": "{item} साठी आवश्यक प्रमाण",
    },
    "missing_unit": {
        "en": "the unit and quantity for {item} (we supply it per {sheet_unit})",
        "hi": "{item} की इकाई और मात्रा (हम इसे {sheet_unit} में देते हैं)",
        "mr": "{item} चे एकक आणि प्रमाण (आम्ही ते {sheet_unit} मध्ये देतो)",
    },
    "unit_mismatch": {
        "en": "whether {item} is required in {sheet_unit} — the quantity you mentioned ({qty}) is on a different basis",
        "hi": "{item} क्या {sheet_unit} में चाहिए — आपने जो मात्रा बताई ({qty}) वह दूसरे आधार पर है",
        "mr": "{item} {sheet_unit} मध्ये हवा आहे का — तुम्ही सांगितलेले प्रमाण ({qty}) वेगळ्या आधारावर आहे",
    },
    "moq": {
        "en": "whether the minimum order of {moq} for {item} can be met",
        "hi": "{item} के लिए न्यूनतम {moq} की शर्त पूरी हो सकती है या नहीं",
        "mr": "{item} साठी किमान {moq} ची अट पूर्ण होऊ शकते का",
    },
    "stock_short": {
        "en": "whether a part delivery of {available} of {item} now, with the balance on the next lot, is acceptable",
        "hi": "{item} की अभी {available} भेजना और शेष अगली खेप में — यह स्वीकार्य है या नहीं",
        "mr": "{item} चे आत्ता {available} पाठवून उर्वरित पुढील तुकडीत — हे स्वीकारार्ह आहे का",
    },
    "out_of_stock": {
        "en": "an alternative or a later delivery for {item}, which is not in stock at present",
        "hi": "{item} के लिए विकल्प या बाद की डिलीवरी, क्योंकि यह अभी स्टॉक में नहीं है",
        "mr": "{item} साठी पर्याय किंवा नंतरची डिलिव्हरी, कारण ते सध्या साठ्यात नाही",
    },
    "ambiguous_match": {
        "en": "which of these you mean by “{item}”: {options}",
        "hi": "“{item}” से आपका मतलब इनमें से कौन सा है: {options}",
        "mr": "“{item}” म्हणजे यापैकी कोणते: {options}",
    },
    "not_found": {
        "en": "the exact make/size and packing for “{item}” — we could not identify it unambiguously in our list",
        "hi": "“{item}” का सटीक ब्रांड/साइज़ और पैकिंग — हम इसे स्पष्ट रूप से नहीं पहचान पाए",
        "mr": "“{item}” चा नेमका ब्रँड/आकार आणि पॅकिंग — आम्हाला ते स्पष्टपणे ओळखता आले नाही",
    },
    "lead_time": {
        "en": "whether {date} is firm, since our lead time is {days} days from order confirmation",
        "hi": "{date} तारीख निश्चित है या नहीं, क्योंकि हमारा लीड टाइम ऑर्डर की पुष्टि से {days} दिन है",
        "mr": "{date} तारीख निश्चित आहे का, कारण आमचा लीड टाइम ऑर्डरच्या पुष्टीपासून {days} दिवस आहे",
    },
    "missing_size": {
        "en": "the size and grade you need for “{item}” — we stock several, and we will not substitute one for another",
        "hi": "“{item}” का साइज़ और ग्रेड — हमारे पास कई प्रकार हैं, और हम एक की जगह दूसरा नहीं देंगे",
        "mr": "“{item}” चा आकार आणि ग्रेड — आमच्याकडे अनेक प्रकार आहेत, आणि आम्ही एकाच्या जागी दुसरे देत नाही",
    },
    "date_ambiguous": {
        "en": "the exact date you need the goods — “{raw}” could be read as two different dates",
        "hi": "माल किस तारीख तक चाहिए — “{raw}” को दो अलग तारीखों की तरह पढ़ा जा सकता है",
        "mr": "माल कोणत्या तारखेपर्यंत हवा — “{raw}” दोन वेगळ्या तारखा म्हणून वाचले जाऊ शकते",
    },
    "past_date": {
        "en": "a delivery date that is not in the past — {date} has already passed",
        "hi": "डिलीवरी की तारीख जो बीत चुकी न हो — {date} बीत चुकी है",
        "mr": "डिलिव्हरीची तारीख जी होऊन गेलेली नाही — {date} होऊन गेली आहे",
    },
    "invalid_quantity": {
        "en": "a valid quantity for {item} — {problem} cannot be quoted",
        "hi": "{item} की सही मात्रा — {problem} पर कोटेशन नहीं दिया जा सकता",
        "mr": "{item} चे योग्य प्रमाण — {problem} वर कोटेशन देता येत नाही",
    },
    "lead_time_unclear": {
        "en": "how long delivery will take — the lead time on our list reads “{raw}”, which we cannot promise a date from",
        "hi": "डिलीवरी में कितना समय लगेगा — हमारी सूची में लीड टाइम “{raw}” लिखा है, जिससे हम तारीख निश्चित नहीं कर सकते",
        "mr": "डिलिव्हरीला किती वेळ लागेल — आमच्या यादीत लीड टाइम “{raw}” आहे, त्यावरून आम्ही तारीख निश्चित करू शकत नाही",
    },
    "price_missing": {
        "en": "a price confirmation for {item}",
        "hi": "{item} के मूल्य की पुष्टि",
        "mr": "{item} च्या किंमतीची पुष्टी",
    },
}

LEAD_INS = {
    "en": "Could you please confirm the following before we finalise the quotation?",
    "hi": "अंतिम कोटेशन देने से पहले कृपया निम्नलिखित की पुष्टि करें:",
    "mr": "अंतिम कोटेशन देण्यापूर्वी कृपया खालील गोष्टींची पुष्टी करा:",
}


def build_clarifications(findings: list[dict], language: str) -> list[str]:
    """findings: [{type, item, sheet_unit, enquiry_unit, qty, moq, available, options, date, days}].

    Returns finished sentences in `language`, falling back to English when no
    template exists (and telling the operator a translation is needed).
    """
    lang = language if language in ("en", "hi", "mr") else "en"
    out: list[str] = []
    # A missing unit subsumes a mismatch question for the same item.
    missing_unit_items = {f.get("item") for f in findings if f["type"] == "missing_unit"}
    for f in findings:
        if f["type"] == "unit_mismatch" and f.get("item") in missing_unit_items:
            continue
        tpl = TEMPLATES.get(f["type"], {}).get(lang)
        if tpl is None:
            tpl = TEMPLATES.get(f["type"], {}).get("en")
        if tpl is None:
            continue
        sentence = tpl.format(**{k: v for k, v in f.items() if k != "type"})
        if sentence not in out:
            out.append(sentence)
    return out


def lead_in(language: str) -> str:
    return LEAD_INS.get(language, LEAD_INS["en"])
