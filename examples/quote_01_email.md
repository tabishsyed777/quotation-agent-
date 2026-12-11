# Quotation draft — ACME-202612-0001

**Status:** 🔴 ESCALATE  
**Prepared:** 2026-12-11T05:10:36  ·  **Approver:** Sales Manager
  
**Escalation:** requested quantity exceeds free stock

> DRAFT — not sent. A human must review this before it goes to the customer.

## B. Quote

| Field | Value |
|---|---|
| Quote no. | ACME-202612-0001 |
| Date | 2026-12-11 |
| Customer | Shreeji Engineering Works |
| Contact | rahul.deshmukh@shreejiengineering.in |
| Deliver to | Plot 22, Bhosari MIDC, Pune 411026 |
| Required date | 2026-12-20 |
| Payment terms | 100% advance against proforma invoice |
| Validity | Valid for 15 days, i.e. until 2026-12-26 |

### Line items

| SKU | Description | Qty | Unit | Rate | Disc. | Amount | Tax | Line total |
|---|---|---:|---|---:|---:|---:|---:|---:|
| B-110 | Cutting Wheel 4 inch<br>*100 x 1.2 x 16 mm* | 10 | box of 25 | INR 412.00 | — | INR 4,120.00 | 18% | INR 4,861.60 |

### ⚠️ Not priced (held back)

These lines appear in the enquiry but are **not** in the quotation because a match, unit basis or availability is unconfirmed.

| Customer wording | Qty | Why it is held back |
|---|---:|---|
| Hex Bolt M10x40 Zinc | 8 boxes | enquiry names 'Hex Bolt M10x40 Zinc' exactly | Enquiry is in box (boxes), the sheet prices per 1000 piece. That conversion is not automatic. |
| Hex Bolt M12x50 Zinc | 20 boxes | enquiry names 'Hex Bolt M12x50 Zinc' exactly | Enquiry is in box (boxes), the sheet prices per 1000 piece. That conversion is not automatic. | A-402: only 18 1000 pcs free against 20.0 requested — short by 2.0 1000 pcs. |

The totals below cover **priced lines only**.

### ⚠️ Stock shortage

The quantities below are the quantities **requested**. They have not been reduced.

| SKU | Requested | Free stock | Short by |
|---|---:|---:|---:|
| A-402 | 20 1000 pcs | 18 1000 pcs | 2 1000 pcs |

This quotation is escalated: the total is withheld until supply is confirmed.

### Totals

| Item | Amount |
|---|---:|
| Merchandise (before discount) | INR 4,120.00 |
| Discount (no slab reached) | INR 0.00 |
| Freight | INR 2,500.00 |
| Packing | INR 0.00 |
| Tax | INR 1,191.60 |
| **Total** | INR 7,811.60 |

**Final total withheld.** Status is not READY FOR REVIEW — the computed figure above is for internal review only and must not be shown to the customer.

**Lead time:** 2-3 days

## C. Covering message

```text
Dear Shreeji Engineering Works,

Thank you for your enquiry. Please find our quotation ACME-202612-0001 below. The commercial terms in this enquiry need internal approval before we can confirm, so treat the figures as indicative until we revert.

  • 10 box of 25 × Cutting Wheel 4 inch = INR 4,120.00

Please note we currently have part of the quantity in stock; we will confirm the supply plan before asking you to accept the final total.

Not yet priced: 8 boxes Hex Bolt M10x40 Zinc; 20 boxes Hex Bolt M12x50 Zinc.

We have deliberately not stated a final total yet.
Lead time: 2-3 days.
Payment terms: 100% advance against proforma invoice.
This quotation is valid until 2026-12-26.

Could you please confirm the following before we finalise the quotation?
  • Whether Hex Bolt M10x40 Zinc is required in 1000 pcs — the quantity you mentioned (8 boxes) is on a different basis
  • Whether Hex Bolt M12x50 Zinc is required in 1000 pcs — the quantity you mentioned (20 boxes) is on a different basis
  • Whether a part delivery of 18 × 1000 pcs of Hex Bolt M12x50 Zinc now, with the balance on the next lot, is acceptable

Warm regards,
Acme Industrial Supplies
Plot 14, MIDC Industrial Area, Nagpur 440016
```

## D. Internal notes

### Item matching

| Customer wording | Qty | Match | SKU | Note |
|---|---:|---|---|---|
| Hex Bolt M10x40 Zinc | 8 boxes | 🟡 POSSIBLE | A-401 | enquiry names 'Hex Bolt M10x40 Zinc' exactly <br> Enquiry is in box (boxes), the sheet prices per 1000 piece. That conversion is not automatic. |
| Hex Bolt M12x50 Zinc | 20 boxes | 🟡 POSSIBLE | A-402 | enquiry names 'Hex Bolt M12x50 Zinc' exactly <br> Enquiry is in box (boxes), the sheet prices per 1000 piece. That conversion is not automatic. <br> A-402: only 18 1000 pcs free against 20.0 requested — short by 2.0 1000 pcs. |
| Cutting Wheel 4 inch | 10 boxes | ✅ EXACT | B-110 | enquiry names 'Cutting Wheel 4 inch' exactly |

### Questions to resolve before sending

- whether Hex Bolt M10x40 Zinc is required in 1000 pcs — the quantity you mentioned (8 boxes) is on a different basis
- whether Hex Bolt M12x50 Zinc is required in 1000 pcs — the quantity you mentioned (20 boxes) is on a different basis
- whether a part delivery of 18 × 1000 pcs of Hex Bolt M12x50 Zinc now, with the balance on the next lot, is acceptable

### Warnings

- A-401: quantity is stated in 'boxes' but the price sheet sells per '1000 pcs'. The line is held back from pricing until the basis is confirmed.
- A-402: quantity is stated in 'boxes' but the price sheet sells per '1000 pcs'. The line is held back from pricing until the basis is confirmed.
- A-402: ordered 20.0, free stock 18 — shortage flagged, final total withheld.
- No discount slab was reached; no discount applied.
- Freight of INR 2,500.00 applied (below free-freight threshold).
- Stock shortfall on A-402 — needs supply confirmation and an approval decision.
- New customer with no verified credit — advance terms apply until the credit check clears.

### Assumptions

- Prices are ex-INR tax as listed in the price sheet and were not adjusted manually.
- Freight and packing follow the configured rules only.
- Quote validity is 15 days from the quote date.
- A human must review and approve before this draft is sent.

_Arithmetic: quote_agent.pricing (Decimal, deterministic). Quote date 2026-12-11._