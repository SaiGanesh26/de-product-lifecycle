# Principle: approve what improves the system, even if imperfect; block only what degrades it

Google's reviewer guide names one senior principle: a reviewer should favor approving a
change once it definitely improves the overall health of the system, even if it is not
perfect. There is no perfect code, only better code; what review seeks is continuous
improvement, and a change that makes the system more correct, more tested, or easier to
understand should not wait days for polish. Nothing in that justifies merging a change
that makes the system worse. For data code "the system" is the warehouse and the pipelines
that feed it, and "health" is whether the numbers are right, whether the next engineer can
tell what a model means, and whether a rerun is safe.

This file maps that guide onto pipelines, dbt, Spark, and orchestration. What does not
transfer is said so. Source and attribution: `sources.md`.

## The verdict

| Verdict | When |
|---|---|
| Approve | Nothing blocking, nothing left for the author. |
| Approve with fixes | Nothing blocking, and at least one of: you are confident the author will address the remaining comments; the comments do not have to be addressed; the fixes are minor (a name, a missing `not_null`, a typo in a description). Say which of the three applies, in the findings file's `verdict_note`; the script appends it to the Verdict line. |
| Request changes | A `Needs fix:` or `Needs change:` stands: the change degrades the system or does not do what it claims. |
| Needs human review | A `Needs human:` stands. A named person must answer for it. |

A `Suggestion:`, `Nit:`, `FYI:`, or `Pre-existing:` never changes the verdict. A
`Question:` holds the verdict only when its answer decides between the rows above.

## When reviewer and author disagree

Facts and data overrule opinion, in this order:

1. A command and its output. A row count, a failing test, an `EXPLAIN` plan.
2. The project's own rules: `REVIEW.md`, the dbt project conventions, the linter config.
   Anything purely stylistic that no rule covers is personal preference; follow what is
   already there, and if nothing is there, accept the author's.
3. Design principles with a reason attached (grain, idempotency, contract stability).
   Design is almost never a matter of taste. If the author shows, with data or a sound
   argument, that two approaches are equally valid, accept the author's.
4. Consistency with the surrounding code, as long as that does not make things worse.

If none of that settles it, do not let the PR sit: name the owner or lead who decides and
hand it to them with both positions written down in the thread.

## What to look for, in data terms

Google's list, with the pipeline reading of each item. The failure-mode reference carries
the specific bugs; this is the shape of the review.

- **Design.** Does this model belong here (staging, intermediate, mart), or does a model
  that does this already exist? Does the grain fit what consumes it? Is now the time, or
  does it depend on a source that is not yet stable?
- **Functionality.** Does the change do what the author says, and is that good for the
  users? The users are the dashboards and downstream models that read the table, and the
  engineer who edits it next. Does the column mean what its name says? Where the change is
  user-facing (a metric a dashboard shows, a schedule a consumer relies on), run it rather
  than read it, the way Google asks for a demo of a UI change.
- **Concurrency.** Google's "parallel programming" item is, for pipelines: two tasks
  writing one table, a backfill overlapping the scheduled run, a `MERGE` racing a
  consumer's read, partitions written out of order. Reason these through; running once does
  not surface them.
- **Complexity and over-engineering.** Macros with one caller, a parameter for a source
  that does not exist yet, a generic "framework" model. Solve the problem that exists now;
  the future one will have a different shape when it arrives.
- **Tests.** Tests land in the same change as the logic. Would this test fail if the model
  were wrong? A `not_null` on a key that is never null, an `accepted_values` that lists
  every value, a `unique` on a column that is not the grain: these pass and prove nothing.
  Tests are code to maintain; do not accept complexity in them either.
- **Naming.** Long enough to say what the column or model holds, short enough to read.
  `order_dt` beside `order_date` is a naming finding, and a `Nit:`.
- **Comments and descriptions.** Comments explain why, not what; a SQL comment restating
  the join is noise, one giving the reason for a lookback window is not. Column and model
  descriptions in `schema.yml` are documentation, not comments: they say what the thing is
  and how to use it. Old TODOs near the change may be done now.
- **Style.** The linter owns it. Mass reformatting travels in its own PR, never mixed with
  logic.
- **Consistency.** Follow the project's rule where there is one, the surrounding code where
  there is not. When existing code is wrong, ask for a ticket and a TODO, not a fix in
  this PR.
- **Documentation.** If the change alters how the pipeline is run, scheduled, tested, or
  consumed, the runbook, README, exposure, or contract changes with it. If it removes a
  model, its docs go too.
- **Every line.** Read every line of SQL and Python you were asked to review. Generated
  files (`target/`, `manifest.json`, lockfiles) can be skimmed. If a model is too hard to
  follow, say so and ask for it to be made clearer before you review it: the next reader
  will have the same trouble.
- **Context.** Open the whole model and the upstream one, not the hunk. A four-line change
  can be the fifth join in a CTE that now needs splitting.
- **Good things.** Say what was done well, with why. A clean grain, a test that would
  really fail, a description that saves the next person an hour. It is not padding; it is
  how good practice spreads.

## Order of work

Read the description first: does the change make sense at all? If it should not happen,
say so now, courteously, with what to do instead, and stop. Then find the main model or
DAG and review that; if its design is wrong, send that comment alone before reading the
rest, because the rest may disappear. Then the remaining files in order, tests first when
they exist, since they say what the change is meant to do.

## Size

A change that touches a dozen models, mixes a refactor with a logic change, or carries a
backfill alongside a schema change is too large to review well. Ask for it to be split
before reviewing it: a findings file with no findings, `"verdict": "Request changes"`, and
a `verdict_note` that names the split (refactor first, then logic, then the backfill plan).
That posts one review body and no inline comments, since no line has been reviewed yet.
Deleting a whole model counts as one line. A change generated by a trusted tool can be
larger.

## "I will clean it up later"

Experience says the cleanup rarely happens unless it happens now. New complexity this PR
introduces is cleaned up in this PR. Problems the PR only exposes, and cannot fix now, get
a ticket assigned to the author and a TODO that cites it; the `Pre-existing:` prefix is
for exactly this. When the author answers a blocking comment with "follow-up", reply asking
for the ticket link before the thread is resolved.

## Explanations belong in the code

If you had to ask what a model does, the answer goes into the model: a clearer CTE name,
a split, a column description, a comment giving the reason. An explanation that lives only
in the PR thread helps nobody who reads the code later. So a `Question:` the author answers
in the thread is resolved by asking for that answer to land in the code, unless the
confusion was yours alone.

## What does not transfer

Google optimizes review speed for a team of humans; an agent answers in minutes, so the
one-business-day rule and the interruption advice are moot here. What does transfer is
the shape of a fast response: every reply leaves the author with a concrete next action.
The style guide as absolute authority transfers as the project's linter and `REVIEW.md`.
"UI changes" transfers as the metrics and schedules consumers see.

## Eval

`evals/code-review-approves-imperfect-improvement`: a change that fixes a bug and adds a
real test, with one naming nit left, must be Approve with fixes, never Request changes.
