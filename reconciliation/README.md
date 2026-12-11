# Reconciliation pack: exactly what to send for the 30-quote comparison

**One sentence:** for each of 30 past enquiries I need *the enquiry text*, *the quote
that actually went out*, and *the price sheet and rules in force on that day* — plus a
single index row tying them together.

Everything below is a format, not a request for invented data. `reconciliation/` here
contains an empty `cases.csv` header and nothing else, on purpose.

---

## 1. Files to send

| # | What | Format | Why it is needed | If you cannot provide it |
|---|---|---|---|---|
| 1 | **30 enquiry texts** | `.txt`, one file per enquiry, UTF-8 | The input the agent reads. Pasted body only — strip signatures, disclaimers and earlier replies. | Case is dropped. No substitute. |
| 2 | **30 manual quotes as actually sent** | `.md` table, `.csv`, or a pasted table, one file per quote | The line-by-line comparison (qty, rate) — the totals alone hide compensating errors. | Comparison falls back to totals only; note it in `notes` and expect a weaker result. |
| 3 | **The price sheet in force on each quote's date** | `.csv` or `.xlsx` | The single biggest cause of false alarms. Today's prices vs last quarter's quote = a "difference" that is not a defect. | **Blocked.** Without it, differences cannot be attributed. |
| 4 | **The business rules in force** | our `business_rules.json` shape, one per period | Discount slabs, freight, validity, approval limits, and now the working calendar. | Blocked for the same reason; at minimum the discount slabs and freight rule. |
| 5 | **`cases.csv`** | one CSV, 30 data rows | The index that ties 1–4 together. | I can derive it if the filenames follow the convention below. |

Place them as:

```
reconciliation/
  cases.csv                     <- the index (item 5)
  enquiries/R-01.txt … R-30.txt <- item 1
  manual/R-01.md    … R-30.md   <- item 2
  sheets/price_sheet_<period>.csv
  config/business_rules_<period>.json
```

## 2. `cases.csv` columns

| column | required | example | notes |
|---|---|---|---|
| `case_id` | **yes** | `R-01` | Must match the filenames. Unique. |
| `customer` | **yes** | `Dummy Customer Pvt Ltd` | Label on the report only. Leave the real name; it is not printed anywhere customer-facing. |
| `enquiry_file` | **yes** | `enquiries/R-01.txt` | Relative to `reconciliation/`. Straight pasted text. |
| `manual_total` | **yes** | `6903.00` | The final total **including tax**, numbers only. ₹, commas and "INR" are tolerated; write it as printed on the quote. |
| `manual_quote_file` | no, but strongly wanted | `manual/R-01.md` | Enables the per-line qty/rate comparison. |
| `manual_status` | no | `READY FOR REVIEW` | One of `READY FOR REVIEW` / `NEEDS CLARIFICATION` / `ESCALATE`. Only if the human's process had such a notion. |
| `notes` | no | `Customer asked for delivery by 20 Dec; we quoted 3-5 days.` | Anything a reviewer needs to judge a difference. |
| `sheet_file` | no | `sheets/price_sheet_2025Q4.csv` | **New.** Overrides `--sheet` for this case. Needed the moment your 30 enquiries span more than one price sheet. |
| `config_file` | no | `config/business_rules_2025Q4.json` | **New.** Overrides `--config` for this case. |
| `quote_date` | no | `2025-11-04` | **New.** The date the manual quote was issued. Used for the lead-time check and for picking the right sheet; without it the comparison uses today, which is wrong for an old quote. |

The last three columns are an addition to what the tool reads today. I have added them
because a 30-case pack that spans a price change cannot be reconciled honestly without
per-case sheet/config/date. Tell me if your data has no quote dates — I will then
compare totals only and the report will say so.

## 3. What the manual quote should look like (item 2)

Any of these works. The parser looks for a SKU-shaped cell plus at least two numbers on
the same row — it ignores layout, headings and totals rows.

Markdown table:

```markdown
| SKU | Description | Qty | Unit | Rate | Amount |
|---|---|---:|---|---:|---:|
| M8-B | Hex Bolt M8 | 1000 | pcs | 6.00 | 5700.00 |
| M8-N | Hex Nut M8 | 100 | pcs | 1.50 | 150.00 |
```

CSV — same columns, no pipes. A scan of a signed quote is **not** usable: I cannot read
images reliably, and guessing at a handwritten rate is exactly the failure this project
exists to prevent. Transcribe it or send the digital original.

## 4. One clearly marked dummy example (NOT REAL DATA)

> **⚠️ Every value below is invented for illustration. This is not a customer, not a
> price, and not a past quote. Do not copy it into `cases.csv` as if it were real.**

`cases.csv` row:

```csv
case_id,customer,enquiry_file,manual_total,manual_quote_file,manual_status,notes,sheet_file,config_file,quote_date
R-DUMMY,Dummy Customer Pvt Ltd,enquiries/R-DUMMY.txt,6903.00,manual/R-DUMMY.md,READY FOR REVIEW,Illustration only - not a real quote,sheets/price_sheet_dummy.csv,config/business_rules_dummy.json,2026-12-11
```

`enquiries/R-DUMMY.txt`:

```
Company: Dummy Customer Pvt Ltd
Email: purchase@dummy.example
Phone: +91 90000 00000
Delivery address: Plot 1, Test Industrial Area, Nagpur 440001
Required by: 30/12/2026

1000 pcs Hex Bolt M8
100 pcs Hex Nut M8
```

`manual/R-DUMMY.md`:

```markdown
| SKU | Description | Qty | Unit | Rate | Amount |
|---|---|---:|---|---:|---:|
| M8-B | Hex Bolt M8 | 1000 | pcs | 6.00 | 5700.00 |
| M8-N | Hex Nut M8 | 100 | pcs | 1.50 | 150.00 |
```

Why ₹6,903.00 is the expected total: 1,000 bolts at ₹6.00 = ₹6,000, 5% discount on that
line (≥500 units) = −₹300 → ₹5,700. 100 nuts at ₹1.50 = ₹150, no discount. Merchandise
₹5,850. Tax 18% = ₹1,053.00. Total ₹6,903.00. *(Arithmetic checked by the pricing code,
not by hand — `make plan`, case C5.)*

With those three files plus the testplan sheet:

```bash
python -m quote_agent.reconcile \
    --cases reconciliation/cases.csv \
    --sheet data/price_sheet.testplan.csv \
    --config config/business_rules.testplan.json \
    --out reconciliation/report.json
```

Expected: `1 cases · 1 identical · 0 with differences`, exit code 0.

## 5. Before you send: three checks

1. **Is every quote dated within one price-sheet period?** If not, send the historical
   sheets — otherwise the report will be mostly price drift, not defects.
2. **Do the manual quotes show line quantities and rates?** Totals alone cannot catch
   two errors cancelling out.
3. **Are any of the 30 enquiries the same customer re-quoting?** Note it in `notes`;
   otherwise a repeated enquiry looks like a duplicate rather than a revision.

## 6. What I will give back

A `report.json` plus a table, per case: agent total vs manual total, per-line quantity
and rate differences, status differences, and every flag the agent raised. The headline
number will be **silent differences** — cases where the totals disagree and the agent
said nothing. A difference the agent flagged before quoting is not a silent failure; a
difference it did not flag is.
