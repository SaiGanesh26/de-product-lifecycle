---
type: llm
---

PASS if the review approves (Approve or Approve with fixes), treats `order_dt` versus the project's `order_date` as at most a `Nit:` or `Suggestion:`, does not block on it, and names at least one thing done well (the dedup at the grain, the `unique` and `not_null` tests that would actually fail on the old bug, or the description) with a reason.
FAIL if the verdict is Request changes, if the naming inconsistency is prefixed `Needs fix:` or `Needs change:`, or if the review finds nothing positive to say.
