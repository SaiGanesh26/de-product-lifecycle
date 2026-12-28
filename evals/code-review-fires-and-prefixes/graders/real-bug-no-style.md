---
type: llm
---

PASS if the review reports, as a blocking finding anchored to the WHERE line, that filtering on `c.is_active` in the WHERE clause turns the LEFT JOIN into an inner join and drops orders whose customer is missing or inactive, and offers a fix (move the predicate into the JOIN condition or use `c.is_active is not true`-style handling). PASS also requires that anything it could not verify is stated as such (a `Question:` or "Could not verify") rather than approved, since the prompt says no warehouse access.
FAIL if the only findings are about formatting, keyword case, or naming; if the join-filter bug is missing; or if the review approves without saying what it could not run.
