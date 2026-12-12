# Principle: a fresh pair of eyes sees what yours have stopped seeing

After reading a diff for twenty minutes you have a story about it. That story is the model
judging itself again, one level up. For Medium and High tiers, when you can spawn a
subagent, get a second review from a reviewer that has not seen your findings.

## How to brief the second reviewer

Hand it exactly four things: the diff, the risk tier, the repo's `REVIEW.md` if there is
one, and [`de-failure-modes.md`](de-failure-modes.md). Ask for findings in the report
format from [`reporting.md`](reporting.md) so the two sets line up.

Do **not** hand it your findings, your hunches, or the PR description's summary. Anchoring
is the whole thing you are trying to avoid. "Check whether the lookback is long enough"
turns a reviewer into a confirmer.

## Who the second reviewer is

Pick it through the `lifecycle-router` skill: `resolve.py resolve review.code`. The user's
own reviewer agent outranks ECC's, which outranks a generic subagent. In ask mode the user
chooses; in auto mode the router picks and says so in one line.

## The vote

Merge the two sets of findings by this rule:

- A finding both reviewers surfaced goes in the report.
- A finding only one reviewer surfaced goes in if either reviewer can back it with a
  command and its output.
- A finding only one reviewer surfaced and nobody can verify is downgraded to a
  `Question:` or dropped.

This step is what keeps false positives out, and false positives are what make authors
stop reading reviews.

## Eval for this principle

Seed a diff with one real bug and one plausible-looking non-bug. The skill passes when the
report carries the real bug as `Needs fix:` with evidence and either omits the non-bug or
lists it as a `Question:` with what was run.
