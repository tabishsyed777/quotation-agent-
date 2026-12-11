# Quotation draft — TST-202612-0001

**Status:** 🟢 READY FOR REVIEW  
**Prepared:** 2026-12-11T05:05:46  ·  **Approver:** Sales Manager

> DRAFT — not sent. A human must review this before it goes to the customer.

## B. Quote

| Field | Value |
|---|---|
| Quote no. | TST-202612-0001 |
| Date | 2026-12-11 |
| Customer | Test Customer Pvt Ltd |
| Contact | purchase@testcustomer.in |
| Deliver to | Nagpur |
| Required date | 2026-12-30 |
| Payment terms | 30% advance, balance on delivery |
| Validity | Valid for 15 days, i.e. until 2026-12-26 |

### Line items

| SKU | Description | Qty | Unit | Rate | Disc. | Amount | Tax | Line total |
|---|---|---:|---|---:|---:|---:|---:|---:|
| M8-B | Hex Bolt M8<br>*M8 x 40 grade 8.8* | 500 | pcs | INR 6.00 | 5.0% | INR 2,850.00 | 18% | INR 3,363.00 |
| M8-N | Hex Nut M8<br>*M8 zinc plated* | 100 | pcs | INR 1.50 | — | INR 150.00 | 18% | INR 177.00 |

### Totals

| Item | Amount |
|---|---:|
| Merchandise (before discount) | INR 3,150.00 |
| Discount (per-line slabs, see line items) | INR 150.00 |
| Freight | INR 0.00 |
| Packing | INR 0.00 |
| Tax | INR 540.00 |
| **Total** | INR 3,540.00 |

**Lead time:** 3-5 days

## C. Covering message

```text
Dear Test Customer Pvt Ltd,

Thank you for your enquiry. Please find our quotation TST-202612-0001 below for your review.

  • 500 pcs × Hex Bolt M8 = INR 2,850.00
  • 100 pcs × Hex Nut M8 = INR 150.00

Estimated order value: INR 3,540.00 (inclusive of tax) as per the attached draft.
Lead time: 3-5 days.
Payment terms: 30% advance, balance on delivery.
This quotation is valid until 2026-12-26.

Warm regards,
Test Co
```

## D. Internal notes

### Item matching

| Customer wording | Qty | Match | SKU | Note |
|---|---:|---|---|---|
| Hex Bolt M8 | 500 pcs | ✅ EXACT | M8-B | enquiry names 'Hex Bolt M8' exactly |
| Hex Nut M8 | 100 pcs | ✅ EXACT | M8-N | enquiry names 'Hex Nut M8' exactly |

### Warnings

- Discount applies to some lines but not others: 0%, 5%.

### Assumptions

- Prices are ex-INR tax as listed in the price sheet and were not adjusted manually.
- Freight and packing follow the configured rules only.
- Quote validity is 15 days from the quote date.
- A human must review and approve before this draft is sent.

_Arithmetic: quote_agent.pricing (Decimal, deterministic). Quote date 2026-12-11._