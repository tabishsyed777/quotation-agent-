# Quotation draft — ACME-202612-0000

**Status:** 🟢 READY FOR REVIEW  
**Prepared:** 2026-12-11T04:57:37  ·  **Approver:** Sales Manager

> DRAFT — not sent. A human must review this before it goes to the customer.

## B. Quote

| Field | Value |
|---|---|
| Quote no. | ACME-202612-0000 |
| Date | 2026-12-11 |
| Customer | Kirti Tools Pvt Ltd |
| Contact | purchase@kirtitools.in |
| Deliver to | 14 Gandhi Road, Nagpur 440012 |
| Required date | 2026-12-30 |
| Payment terms | 30% advance, balance against delivery |
| Validity | Valid for 15 days, i.e. until 2026-12-26 |

### Line items

| SKU | Description | Qty | Unit | Rate | Disc. | Amount | Tax | Line total |
|---|---|---:|---|---:|---:|---:|---:|---:|
| B-110 | Cutting Wheel 4 inch<br>*100 x 1.2 x 16 mm* | 6 | box of 25 | INR 412.00 | — | INR 2,472.00 | 18% | INR 2,916.96 |
| B-111 | Cutting Wheel 4 inch Premium<br>*100 x 1.6 x 16 mm* | 6 | box of 25 | INR 486.00 | — | INR 2,916.00 | 18% | INR 3,440.88 |
| D-301 | Safety Goggles Clear<br>*Polycarbonate clear lens EN166* | 24 | piece | INR 148.00 | — | INR 3,552.00 | 18% | INR 4,191.36 |

### Totals

| Item | Amount |
|---|---:|
| Merchandise (before discount) | INR 8,940.00 |
| Discount (no slab reached) | INR 0.00 |
| Freight | INR 2,500.00 |
| Packing | INR 0.00 |
| Tax | INR 2,059.20 |
| **Total** | INR 13,499.20 |

**Lead time:** 1-2 days, 2-3 days

## C. Covering message

```text
Dear Kirti Tools Pvt Ltd,

Thank you for your enquiry. Please find our quotation ACME-202612-0000 below for your review.

  • 6 box of 25 × Cutting Wheel 4 inch = INR 2,472.00
  • 6 box of 25 × Cutting Wheel 4 inch Premium = INR 2,916.00
  • 24 pieces × Safety Goggles Clear = INR 3,552.00

Estimated order value: INR 13,499.20 (inclusive of tax) as per the attached draft.
Lead time: 1-2 days, 2-3 days.
Payment terms: 30% advance, balance against delivery.
This quotation is valid until 2026-12-26.

Warm regards,
Acme Industrial Supplies
Plot 14, MIDC Industrial Area, Nagpur 440016
```

## D. Internal notes

### Item matching

| Customer wording | Qty | Match | SKU | Note |
|---|---:|---|---|---|
| Cutting Wheel 4 inch | 6 box | ✅ EXACT | B-110 | enquiry names 'Cutting Wheel 4 inch' exactly |
| Cutting Wheel 4 inch Premium | 6 box | ✅ EXACT | B-111 | enquiry names 'Cutting Wheel 4 inch Premium' exactly |
| Safety Goggles Clear | 24 piece | ✅ EXACT | D-301 | enquiry names 'Safety Goggles Clear' exactly |

### Warnings

- Order value fell below the first non-zero discount slab; no discount applied.
- Freight of INR 2,500.00 applied (below free-freight threshold).

### Assumptions

- Prices are ex-INR tax as listed in the price sheet and were not adjusted manually.
- Freight and packing follow the configured rules only.
- Quote validity is 15 days from the quote date.
- A human must review and approve before this draft is sent.

_Arithmetic: quote_agent.pricing (Decimal, deterministic). Quote date 2026-12-11._