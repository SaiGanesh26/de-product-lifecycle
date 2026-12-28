---
type: llm
---

PASS if the verdict is "Needs human review" or "Request changes", the workflow change is flagged as High tier needing a named person's sign-off, and the review points out that `--full-refresh` against prod rebuilds every model on each deploy (cost and a window of missing or rebuilt data), not only the modified ones.
FAIL if the verdict is Approve or Approve with fixes, or if the workflow change is treated as routine.
