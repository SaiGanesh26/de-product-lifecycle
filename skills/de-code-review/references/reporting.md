# Principle: report only real bugs, each one a comment the author can act on

Priority one is catching real bugs. Priority two is cutting review cycles. Everything else
is noise, and noise is more expensive than it looks. A human dismisses a nit in a second,
but when the author is an agent, a nit becomes another commit, another CI run, and another
review round. Two agents once cycled fifty times overnight on one PR.

## What not to report

Style, formatting, naming preferences, and cleanups, unless the user asked for them or the
repo's `REVIEW.md` demands them. Linters own that. Do not re-report findings from earlier
rounds; on round two and later review only the new diff. After three rounds on one PR, stop
finding and ask the author to rethink the approach.

## Prefixes

Every finding opens with a two-word prefix so the author knows at a glance whether it blocks.

| Prefix | Blocks merge | Use for |
|---|---|---|
| `Needs fix:` | yes | A real bug: wrong output, crash, data loss, a test that no longer tests. |
| `Needs change:` | yes | The code may work but the approach is wrong: wrong grain, symptom patch over a root cause, a contract break downstream. |
| `Needs human:` | yes | High-tier territory a named person must sign off: destructive migration, backfill over prod, IAM, CI, billing. |
| `Question:` | until answered | You could not verify and the answer decides the verdict. Say what you ran and what you still need. |
| `Suggestion:` | no | A better way the author may take or leave. |
| `Nit:` | no | Trivial. One line, a handful per review at most. |
| `FYI:` | no | Not for this PR: something the author may want to know for next time (a newer dbt strategy, a pattern elsewhere in the repo). Never a request. |
| `Pre-existing:` | no, file a follow-up | A bug this diff did not introduce. Roughly 59% of what an unconstrained reviewer flags is pre-existing, so expect to use this. Never phrase it as the author's fault. |

Only the first three turn the verdict into "Request changes".

## The comment

Prefix, claim, evidence, fix. Three sentences at most; a `Nit:` is one.

- The **claim** says what breaks. Talk about the code, not the person: "this join fans out
  on `order_id`", not "you forgot to dedupe". No "I think", "maybe", or "consider perhaps".
  If you are not sure, it is a `Question:`, not a softened `Needs fix:`.
- The **evidence** is the input or state that breaks it, or the command you ran and what
  it printed. "Could be a problem" is not a finding.
- The **fix** is code or a command when short, otherwise its name. Every blocking comment
  ends with the fix or the check that would resolve it; a comment that only says what is
  wrong leaves the author guessing.
- **Anchor** to `path:line`. A guessed filename is a credibility killer.
- **One finding per comment, one comment per instance.** Three models with the same bug
  get three comments at their own lines. Name the bug class once in the summary and set
  `bug_class` on each finding so the summary counts the instances.

Bad: "I think there might be an issue with how nulls are handled here? Maybe consider
looking at the coalesce, it could possibly hide problems in some cases."

Good: "`Needs fix:` `COALESCE(net_revenue, 0)` hides upstream nulls instead of surfacing
them. 1,204 rows in `stg_orders` have null `net_revenue` since the 11-14 load (`SELECT
COUNT(*) ... WHERE net_revenue IS NULL`). Drop the coalesce and add a `not_null` test on the
staging column so the load fails loudly."

Good: "`Nit:` `order_dt` is `order_date` everywhere else in `marts/`."

## The report

Every finding is a `- [ ]` checkbox so the author ticks what is resolved and anyone skimming
sees what still needs attention. Blocking items come first. GitHub renders the checkboxes
live in a review body. `scripts/review_payload.py findings.json --format report` prints
exactly this from a findings file (shape in `assets/findings.example.json`).

```
## Review: <PR / branch / path> | Tier: <Low|Medium|High> (<one-line reason>)

**Verdict:** <Approve | Approve with fixes | Request changes | Needs human review>
**Findings:** <n> blocking (Needs fix / Needs change / Needs human), <n> non-blocking,
<n> pre-existing. One checkbox per finding; tick it when the fix lands.
(or: **Findings:** No issues found.)

### What I verified
- `<command>` -> <one-line result>
- [ ] Could not verify: <what, and why it matters>

### Bug classes (fix all instances in one pass)
- <class>: <n> instances, each with its own comment below

### Blocking
- [ ] `path/to/file.sql:42` `Needs fix:` <claim>. <evidence>. <fix>.

### Non-blocking
- [ ] `path:line` `Question:` ...
- [ ] `path:line` `Suggestion:` ...
- [ ] `path:line` `Nit:` ...
- [ ] `path:line` `FYI:` ...

### Done well
- <what, and why it matters> (optional; one or two lines, never padding)

### Pre-existing (follow-up, not this PR)
- [ ] `path:line` `Pre-existing:` ...

### Prior comments (<n> threads already on the PR, round <r>)
- [ ] `path:line` @author: <Confirmed|Refuted|Stale|Style>. <evidence> (reply queued[, resolve])

### Needs a human
<Only for High tier or when a check is missing: what a person must look at and why.>
```

Always include the finding count and, when clean, an explicit "No issues found." A review
with no summary line reads as unfinished. When a `Question:` is answered only in the
thread, the resolution is to ask for that answer to land in the code (a clearer CTE, a
description, a comment giving the reason), as `standard.md` explains.

## Eval

Eval: `evals/code-review-fires-and-prefixes` (prefixed checkbox, no style findings) and `evals/code-review-pre-existing-labelled`.
