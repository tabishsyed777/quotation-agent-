# Price sheet format

One CSV, UTF-8, first row is the header. Column order does not matter; names
are matched case-insensitively.

| column | required | notes |
|---|---|---|
| `sku` | yes | unique, free text (e.g. `A-401`) |
| `name` | yes | canonical customer-facing description |
| `aliases` | no | `;` or `|` separated alternative names customers use. Keep these short and discriminative — a generic alias like "bolt" will cause POSSIBLE matches, which is intended. |
| `specification` | yes | grade/size/material. Shown to the customer. |
| `unit` | yes | the unit the price applies to. `1000 pcs`, `box of 25`, `piece`, `set`, `pair - size 9`. Never write a unit you cannot honour exactly. |
| `unit_price` | yes | ex-tax, in `currency`. Blank or 0 means "cannot quote" — the agent will refuse to price it rather than guess. |
| `tax_rate` | yes | percent, e.g. `18` |
| `moq` | yes | minimum order quantity **in the same unit as `unit_price`** |
| `stock` | yes | current free stock in that unit. Leave blank if unknown; blank is treated as "unknown", not "zero". |
| `lead_time` | yes | free text, printed verbatim on the quote (e.g. `3-5 days`). Never a promise the agent made up. |

## Rules the loader enforces

- Duplicate SKUs are rejected.
- `unit_price` and `moq` must be numbers; `tax_rate` 0–100.
- An alias must not be shared by two SKUs — that would make an EXACT match
  ambiguous. If it is shared, the loader warns and the matcher degrades such
  matches to POSSIBLE.
- `stock` blank is unknown; `stock = 0` means out of stock.
