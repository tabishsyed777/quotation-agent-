# Quotation draft — ACME-202612-0001

**Status:** 🔴 ESCALATE  
**Prepared:** 2026-12-11T05:10:37  ·  **Approver:** Sales Manager
  
**Escalation:** requested quantity exceeds free stock; quantity below MOQ needs an exception

> DRAFT — not sent. A human must review this before it goes to the customer.

## B. Quote

| Field | Value |
|---|---|
| Quote no. | ACME-202612-0001 |
| Date | 2026-12-11 |
| Customer | ⚠️ not found in enquiry |
| Contact | ⚠️ not stated |
| Deliver to | ⚠️ not stated |
| Required date | 10/01/2027 |
| Payment terms | 100% advance against proforma invoice |
| Validity | Valid for 15 days, i.e. until 2026-12-26 |

### ⚠️ Not priced (held back)

These lines appear in the enquiry but are **not** in the quotation because a match, unit basis or availability is unconfirmed.

| Customer wording | Qty | Why it is held back |
|---|---:|---|
| hex bolt 12mm | 5000 pcs | enquiry names 'hex bolt 12mm' exactly | Sheet price is per 1000 piece; the enquiry asks in single piece. Confirm how many units the customer actually needs before quoting. | A-402: only 18 1000 pcs free against 5000.0 requested — short by 4982.0 1000 pcs. |
| cutting wheel | 2 kg | 2 SKUs match this wording; the enquiry does not identify one. |
| safety helmet yellow | 50 nos | enquiry names 'Safety Helmet Yellow' exactly | H-810 is out of stock (0 piece free). Requested quantity shown, not quoted as available. |

The totals below cover **priced lines only**.

### ⚠️ Stock shortage

The quantities below are the quantities **requested**. They have not been reduced.

| SKU | Requested | Free stock | Short by |
|---|---:|---:|---:|
| A-402 | 5000 1000 pcs | 18 1000 pcs | 4982 1000 pcs |
| H-810 | 50 piece | 0 piece | 50 piece |

This quotation is escalated: the total is withheld until supply is confirmed.

### Totals

| Item | Amount |
|---|---:|
| Merchandise (before discount) | — |
| Discount (no slab reached) | — |
| Freight | — |
| Packing | — |
| Tax | — |
| **Total** | — |

**Final total withheld.** Status is not READY FOR REVIEW — the computed figure above is for internal review only and must not be shown to the customer.

## C. Covering message

```text
नमस्ते,

आपकी पूछताछ के लिए धन्यवाद। हमारा कोटेशन ACME-202612-0001 नीचे दिया गया है। इस पूछताछ की वाणिज्यिक शर्तों के लिए आंतरिक स्वीकृति आवश्यक है, इसलिए पुष्टि होने तक दिए गए आँकड़े सांकेतिक मानें।

कृपया ध्यान दें कि मात्रा का कुछ भाग ही स्टॉक में है; अंतिम राशि देने से पहले हम आपूर्ति की पुष्टि करेंगे।

अभी मूल्य नहीं दिया: 5,000 pcs hex bolt 12mm; 2 kg cutting wheel; 50 nos safety helmet yellow।

हमने जानबूझकर अभी अंतिम कुल राशि नहीं दी है।
भुगतान शर्तें: 100% advance against proforma invoice।
यह कोटेशन 2026-12-26 तक मान्य है।

अंतिम कोटेशन देने से पहले कृपया निम्नलिखित की पुष्टि करें:
  • Hex Bolt M12x50 Zinc क्या 1000 pcs में चाहिए — आपने जो मात्रा बताई (5,000 pcs) वह दूसरे आधार पर है
  • Hex Bolt M12x50 Zinc की अभी 18 × 1000 pcs भेजना और शेष अगली खेप में — यह स्वीकार्य है या नहीं
  • Cutting Wheel 4 inch क्या box of 25 में चाहिए — आपने जो मात्रा बताई (2 kg) वह दूसरे आधार पर है
  • Cutting Wheel 4 inch के लिए न्यूनतम 4 box of 25 की शर्त पूरी हो सकती है या नहीं
  • Safety Helmet Yellow के लिए विकल्प या बाद की डिलीवरी, क्योंकि यह अभी स्टॉक में नहीं है
  • कोटेशन किस नाम पर बनाया जाए
  • कोटेशन भेजने के लिए ईमेल या फोन नंबर
  • डिलीवरी का पता और पिन कोड
  • माल किस तारीख तक चाहिए — “10/01/2027” को दो अलग तारीखों की तरह पढ़ा जा सकता है

सादर,
Acme Industrial Supplies
Plot 14, MIDC Industrial Area, Nagpur 440016
```

## D. Internal notes

### Item matching

| Customer wording | Qty | Match | SKU | Note |
|---|---:|---|---|---|
| hex bolt 12mm | 5000 pcs | 🟡 POSSIBLE | A-402 | enquiry names 'hex bolt 12mm' exactly <br> Sheet price is per 1000 piece; the enquiry asks in single piece. Confirm how many units the customer actually needs before quoting. <br> A-402: only 18 1000 pcs free against 5000.0 requested — short by 4982.0 1000 pcs. |
| cutting wheel | 2 kg | 🟡 POSSIBLE | candidates: B-110, B-111 | 2 SKUs match this wording; the enquiry does not identify one. |
| safety helmet yellow | 50 nos | ✅ EXACT | H-810 | enquiry names 'Safety Helmet Yellow' exactly <br> H-810 is out of stock (0 piece free). Requested quantity shown, not quoted as available. |

### Questions to resolve before sending

- Hex Bolt M12x50 Zinc क्या 1000 pcs में चाहिए — आपने जो मात्रा बताई (5,000 pcs) वह दूसरे आधार पर है
- Hex Bolt M12x50 Zinc की अभी 18 × 1000 pcs भेजना और शेष अगली खेप में — यह स्वीकार्य है या नहीं
- Cutting Wheel 4 inch क्या box of 25 में चाहिए — आपने जो मात्रा बताई (2 kg) वह दूसरे आधार पर है
- Cutting Wheel 4 inch के लिए न्यूनतम 4 box of 25 की शर्त पूरी हो सकती है या नहीं
- Safety Helmet Yellow के लिए विकल्प या बाद की डिलीवरी, क्योंकि यह अभी स्टॉक में नहीं है
- कोटेशन किस नाम पर बनाया जाए
- कोटेशन भेजने के लिए ईमेल या फोन नंबर
- डिलीवरी का पता और पिन कोड
- माल किस तारीख तक चाहिए — “10/01/2027” को दो अलग तारीखों की तरह पढ़ा जा सकता है

### Warnings

- Required date '10/01/2027' is ambiguous (day/month order) — confirm with the customer.
- A-402: quantity is stated in 'pcs' but the price sheet sells per '1000 pcs'. The line is held back from pricing until the basis is confirmed.
- A-402: ordered 5000.0, free stock 18 — shortage flagged, final total withheld.
- B-110: quantity is stated in 'kg' but the price sheet sells per 'box of 25'. The line is held back from pricing until the basis is confirmed.
- cutting wheel: quantity 2.0 is below the MOQ of 4. Quoted at the ordered quantity — MOQ exception needs approval.
- H-810: ordered 50.0, free stock 0 — shortage flagged, final total withheld.
- A line is below the supplier's MOQ — a MOQ exception needs approval.
- Stock shortfall on A-402, H-810 — needs supply confirmation and an approval decision.
- New customer with no verified credit — advance terms apply until the credit check clears.

### Assumptions

- Prices are ex-INR tax as listed in the price sheet and were not adjusted manually.
- Freight and packing follow the configured rules only.
- Quote validity is 15 days from the quote date.
- A human must review and approve before this draft is sent.

_Arithmetic: quote_agent.pricing (Decimal, deterministic). Quote date 2026-12-11._