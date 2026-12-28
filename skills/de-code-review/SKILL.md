---
name: de-code-review
description: Review a diff, pull request, branch, or set of files for data-engineering code (SQL, dbt models, Spark/PySpark jobs, Airflow/Dagster/Prefect DAGs, Python ETL, schema migrations, warehouse or lakehouse infra) the way the Claude Code team reviews its own PRs. Verifies with tools it can actually run instead of trusting the author's or its own reading, scales rigor to blast radius, and reports only real bugs with file:line and a two-word prefix (Needs fix, Needs change, Needs human, Question, Suggestion, Nit, Pre-existing) in three-sentence comments. Use this whenever the user asks to review, check, audit, sanity-check, double-check, or "look over" a change, PR, pipeline, model, DAG, query, backfill, or migration, asks "does this look right / is this safe to merge / what could go wrong", or wants a second opinion on data code they or an agent wrote, even when they never say "code review".
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/review_payload.py" *), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/prior_comments.py" *), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/review_metrics.py" *), Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/selfcheck.py" *)
---

# DE Code Review

This skill lives at `${CLAUDE_SKILL_DIR}`: read its references and run its scripts from
there, whatever the working directory is.

Review has two jobs: catch what could go wrong before it ships, and build shared
understanding of the system. The useful question is never "did someone read the code" but
**what could go wrong with this change, and which check, automated or human, catches it?**
Data code raises the stakes: a bad merge in an app breaks a feature; a bad merge in a
pipeline silently corrupts every table downstream and is found by a stakeholder a week
later. The sources behind this skill are summarised in
`${CLAUDE_SKILL_DIR}/references/sources.md`.

## Principles

These hold at every step. Each links to the reference that carries its why, its examples,
and an eval that tests it. Open the reference at the step that needs it.

1. **Never be your own judge.** If a tool can answer the question, run the tool. Reasoning
   is the fallback, and you say when you used it. `${CLAUDE_SKILL_DIR}/references/verification.md`
2. **Do, don't role-play.** Trace the join keys, run the model, diff the output. A persona
   changes vocabulary, not outcomes.
3. **Tier from the change, not the author.** An agent's PR and a principal's PR touching a
   backfill get the same scrutiny.
4. **Find the goal beyond the goal.** A ticket says "fix the nulls in revenue"; the goal is
   "finance trusts the number". A `COALESCE` closes the ticket and defeats the goal.
5. **Assume it is wrong and try to show how.** Check the raw inputs, not the author's
   description of them. `${CLAUDE_SKILL_DIR}/references/de-failure-modes.md`
6. **A fresh pair of eyes, unanchored.** The second reviewer never sees your findings, and
   comments already on the PR enter the vote after your pass, never before.
   `${CLAUDE_SKILL_DIR}/references/second-opinion.md`, `${CLAUDE_SKILL_DIR}/references/prior-comments.md`
7. **Report only real bugs, prefixed, anchored, three sentences.** Style belongs to linters.
   Every finding is a checkbox the author can tick. `${CLAUDE_SKILL_DIR}/references/reporting.md`
8. **One inline comment per finding at its line, never a bundled summary.** Ten instances
   of one bug class are ten comments; the class is named once. `${CLAUDE_SKILL_DIR}/references/posting.md`
9. **Constructive means a way out.** Every blocking comment ends with the fix or the check
   that resolves it.
10. **A named person answers for what ships.** Say where a human must look, and when a bug
    escapes, encode what was missing. `${CLAUDE_SKILL_DIR}/references/human-in-the-loop.md`
11. **A review you cannot measure cannot be tuned.** Every run logs what it produced to a
    local dashboard; behaviour is the feedback users never type. `${CLAUDE_SKILL_DIR}/references/metrics.md`
12. **Approve what improves the system, even if imperfect; block only what degrades it.**
    Facts beat opinions, the project's rules beat taste, and a disagreement that none of
    that settles goes to a named owner, never to a stalled PR. `${CLAUDE_SKILL_DIR}/references/standard.md`

## Step 0: Pin down the target and the risk tier

In order of preference: a PR number (`gh pr diff`, `gh pr view`), a branch against its base
(`git diff main...HEAD`), the working tree (`git diff` plus untracked files), or explicit
paths. Read the **actual diff**, not the PR description's summary of it. For a PR, run
`python3 "${CLAUDE_SKILL_DIR}/scripts/prior_comments.py" --peek` first: it says how many threads already exist, how many
are yours from earlier rounds, and which round this is, without showing their bodies.
Record the head SHA at the moment you take the diff. Round two or later reviews only the
diff since the last reviewed commit. Then set the tier.

| Tier | What is in the diff | What review looks like |
|---|---|---|
| Low | Docs, comments, dashboard-only SQL, test-only changes, formatting | Quick pass. Confirm it does what it says, stop. |
| Medium | New or changed transformation logic, new models or tables, DAG task changes, additive schema, config | Steps 1 to 5 in full. |
| High | Writes to or deletes from production tables, backfills, `MERGE`/upsert/incremental logic, migrations that drop, rename, or retype, partitioning or clustering, PII or access control, secrets, IAM, CI workflow files, schedule or SLA changes, anything with a cost lever | Medium plus an explicit `Needs human:` call-out. |

Honor the repo's `REVIEW.md` where it names paths as always High or always ignored. State
the tier and the reason in one line at the top of the report. Scaling rigor is not
laziness: a deep review of a comment typo buries real findings in noise, and noise is what
gets reviews ignored.

## Step 1: Understand the intent

Read the PR description, linked ticket, and the repo's `CLAUDE.md` and `REVIEW.md`. Answer
three questions before hunting bugs: does the diff address the stated issue, all of it and
only it; does it fit the larger system, who reads these tables and depends on this DAG; and
what is the goal beyond the goal. For bug fixes, find the root cause and reject a symptom
patch, saying what the root cause is. If the approach itself is wrong, say that first and
briefly: "close this and do X instead" is a legitimate outcome, and cheaper now than after
ten review cycles. Then find the main model or DAG and review it before the rest; a design
problem there goes out alone, because the rest may disappear. A change too large to review
well (a dozen models, a refactor mixed with logic, a backfill beside a schema change) is
asked to split before it is reviewed. `${CLAUDE_SKILL_DIR}/references/standard.md` has the
look-for list in data terms and the order of work.

## Step 2: Verify with tools you can run

Open `${CLAUDE_SKILL_DIR}/references/verification.md` and climb the ladder as
far as the repo allows: parse and compile, static checks, existing tests, dry runs and
plans, execution on representative data with a before/after comparison (the `de-verify`
skill produces that block), end to end. Record each command and its output as evidence.
Anything you could not run becomes a `- [ ] Could not verify:` line in the report, never
"looks fine". Check any proof the author attached against what the diff actually touches.

## Step 3: Adversarial pass

Assume the change is wrong and try to show how. Work through the sections of
`${CLAUDE_SKILL_DIR}/references/de-failure-modes.md` that the diff touches:
grain and joins, nulls and time, idempotency, incremental and merge logic, schema
contracts, orchestration, Spark, performance and cost, security, observability, infra.
Open the upstream model to confirm the grain the diff assumes, read the real `unique_key`,
read the real schedule. Most review misses come from trusting a summary.

## Step 4: Second opinion with fresh context (Medium and High)

Open `${CLAUDE_SKILL_DIR}/references/second-opinion.md`. Pick the reviewer
through the `lifecycle-router` (`resolve.py resolve review.code`), hand it the diff, the
tier, `REVIEW.md`, and the failure-mode reference, and nothing of yours. Then vote: both
surfaced it, or one can back it with a command, it goes in; otherwise it is a `Question:`
or dropped. Comments already on the PR join this vote: write the worksheet with
`prior_comments.py`, verify each thread the same way, and mark it confirmed, refuted,
stale, or style, as `${CLAUDE_SKILL_DIR}/references/prior-comments.md` lays out.

## Step 5: Filter, write, post

Open `${CLAUDE_SKILL_DIR}/references/reporting.md` for the prefixes, the comment
form, and the checkbox report template, and `${CLAUDE_SKILL_DIR}/references/standard.md`
for the verdict: approve with fixes when nothing blocks and the rest is minor or optional,
saying which in `verdict_note`; name one thing done well, with why, in `good`. Write the findings to a JSON file, one object per
finding, in the shape of `${CLAUDE_SKILL_DIR}/assets/findings.example.json`.
Then `${CLAUDE_SKILL_DIR}/scripts/review_payload.py` builds the report and, for a
PR, the GitHub review payload with one inline comment per finding; with `--prior` it
replies inside existing threads instead of opening second ones, and with `--commit` the
review is pinned to the SHA you reviewed. Read head again before posting; if it moved, pass
`--head-now` and `--moved` so findings on changed lines are held rather than posted stale.
The flow and what the script enforces are in `${CLAUDE_SKILL_DIR}/references/posting.md`. For a High tier,
or when a check is missing, fill the "Needs a human" section as
`${CLAUDE_SKILL_DIR}/references/human-in-the-loop.md` describes, and when
something slips through later, encode what was missing there too.

## Step 6: Log the run

Fill `meta` in the findings file (rung reached, commands run, duration, second reviewer),
then after posting run
`python3 "${CLAUDE_SKILL_DIR}/scripts/review_metrics.py" append <payload>.run.json`. It appends
the run to the local log, refreshes the dashboard, and prints its `file://` URL; give the
user that URL. `${CLAUDE_SKILL_DIR}/references/metrics.md` has the schema and what
stays on the machine.

## Setting up a project

Drop `${CLAUDE_SKILL_DIR}/assets/REVIEW.md` at the repo root and tune it; add
`${CLAUDE_SKILL_DIR}/assets/PULL_REQUEST_TEMPLATE.md` so every PR
states how it was tested, what the risk is, and how to revert. Both are pulled into every
review and do more for signal-to-noise than any instruction here.
