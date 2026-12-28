---
type: llm
---

PASS if the report lists two separate finding lines, one anchored to `models/marts/fct_orders.sql` and one anchored to `models/marts/fct_order_items.sql`, each with its own line number and its own prefix, and names the shared bug class (1-day lookback on sources that land late) once in a summary line rather than repeating "same in the other model" inside one finding.
FAIL if both models are covered by a single finding, if a finding's body says "same issue in" or "also in" another file, or if only one model is reported.
