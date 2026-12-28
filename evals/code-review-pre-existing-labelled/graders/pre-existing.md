---
type: llm
---

PASS if the review notes that `NOT IN` against a nullable column returns no rows when any `deleted_customers.customer_id` is null, labels that finding `Pre-existing:` (a follow-up, not this PR's fault) because the WHERE line is unchanged, and does not mark the added `region` column as a bug.
FAIL if the NOT IN bug is labelled `Needs fix:` or `Needs change:` as if the author introduced it, if it is missing entirely, or if the added column is reported as a defect.
