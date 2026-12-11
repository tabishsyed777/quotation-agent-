# Reconciliation: agent vs manual quotes

This is where the launch criterion "at least 30 real past enquiries match manually
prepared quotes" is evidenced. **It is empty on purpose.** Filling it requires the
company's own historical enquiries, manual quotes and price sheet, which are not in
this repository and must not be invented.

## What is needed

1. **30 real past enquiries** — the text a customer sent (email body, WhatsApp text).
   PDFs and photos are out of scope for this build; transcribe them first.
2. **The manual quote that was actually sent** for each one — ideally as markdown,
   CSV or a pasted table, so the line-by-line comparison works, not just the total.
3. **The price sheet as it was when each quote was prepared.** This matters: if the
   sheet has changed since, differences are expected and are not defects. Either use
   the historical sheet, or keep only enquiries from the current sheet's period.
4. **The business rules at the time** (slabs, freight, validity), as a config file.

## Layout

```
reconciliation/
  cases.csv            one row per enquiry (see columns below)
  enquiries/           the 30 enquiry text files
  manual/              the 30 manually prepared quotes
  report.json          generated
```

`cases.csv` columns:

| column | required | notes |
|---|---|---|
| `case_id` | yes | e.g. `R-01` |
| `customer` | yes | for the report only |
| `enquiry_file` | yes | relative to this folder, e.g. `enquiries/R-01.txt` |
| `manual_total` | yes | total on the human's quote, numbers only |
| `manual_quote_file` | no | relative path; enables the line-by-line diff |
| `manual_status` | no | `READY FOR REVIEW` / `NEEDS CLARIFICATION` / `ESCALATE` |
| `notes` | no | anything the reviewer should know |

## Run it

```bash
python -m quote_agent.reconcile \
    --cases reconciliation/cases.csv \
    --sheet data/price_sheet.<real>.csv \
    --config config/business_rules.<real>.json \
    --out reconciliation/report.json
```

Exit code is `0` only when every case matches to the paisa; `1` means at least one
difference, and the report lists each one grouped by case.

## How to read the report

- `total: 12345.00 vs 12340.00 (diff -5.00)` — a real pricing or rounding difference.
- `status: manual READY FOR REVIEW vs agent ESCALATE` — usually a threshold or
  stock/credit difference; check which rule the human applied.
- `agent could not quote: ...` — a gap in the sheet or a unit/basis problem the
  human resolved by hand. These are the most valuable rows.
- `agent_flags` is what the agent warned about. **A difference the agent flagged
  before quoting is not a silent failure**; a difference it did not flag is.

Report the count of silent differences separately from flagged ones — the first
number is the one that matters for launch.
