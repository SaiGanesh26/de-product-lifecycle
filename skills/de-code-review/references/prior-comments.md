# Principle: comments already on the PR are a reviewer in the vote, not a shortcut past it

A PR that a bot or a colleague has already reviewed carries findings. Re-posting them wastes
a round; ignoring them leaves the author with two reviewers to satisfy; starting from them
inherits the other reviewer's blind spots and anchors yours. So prior comments enter the
review exactly where the second opinion does: after your own pass, as one more set of
findings to vote on and verify. What a bot flagged is already visible to everyone. The
dangerous findings are the ones nobody flagged, and a comment-led pass will not look for
them.

Where this does make the cycle faster: no duplicate threads, bot noise turned into resolved
threads with a reason, and on round two and later a clear view of what round one asked for
so you check that each fix landed instead of re-reading the whole diff.

## Your own comments from the last round

On round two the threads the skill posted in round one are prior threads too, and that is
the point: each one is checked for a landed fix, answered in its own thread, and never
posted twice. The worksheet knows which threads are yours because every body the payload
script emits carries a hidden marker, `<!-- de-code-review run:<id> install:<id> -->`,
which GitHub hides when rendering and returns through the API. A thread whose install id
matches this machine's is flagged `self` and sorted first as "yours, round N". A thread in
the skill's comment shape without a matching marker is `skill_authored` but not yours: a
colleague running the same plugin, or a thread from before the marker existed. Those are
verified from scratch like a bot's.

For a self thread the statuses read: `stale` when a later commit changed the lines (reply
"fixed in abc123, resolving"), `confirmed` when it still applies (your finding at that
line becomes a reply "still applies on the current head", never a second comment), and
`refuted` when the author answered with a reason that holds (reply "agreed, resolving").

## Step 0: peek, do not read

```bash
python3 scripts/prior_comments.py --repo owner/repo --pr 42 --peek
```

Counts only: threads, how many are yours and from which rounds, bot versus human, outdated
threads, paths with threads, the round number, and the last commit reviewed. No comment
bodies, so nothing anchors you. Round two or later means the diff to review is
`git diff <last commit reviewed>...HEAD`, not the whole PR. Three or more rounds means stop
finding and ask the author to rethink the approach.

Record the head SHA you review at the same moment you take the diff, from one fetch, so the
line numbers and the commit cannot disagree:

```bash
gh pr view 42 --json headRefOid --jq .headRefOid > reviewed.sha   # or git rev-parse FETCH_HEAD after fetching pull/42/head
gh pr diff 42 > pr.diff
```

## Step 4: triage each thread with the principles

After your own findings exist, write the worksheet and read it:

```bash
python3 scripts/prior_comments.py --repo owner/repo --pr 42 --out prior.json
python3 scripts/prior_comments.py --repo owner/repo --pr 42 --format md   # to read
```

For every thread, apply the same test you apply to your own findings, then set `status`
and `note` in `prior.json`:

| Status | When | What the note holds |
|---|---|---|
| `confirmed` | You verified it with a command, or your own pass found the same thing | The command and its output, or nothing if your finding at that line carries it |
| `refuted` | You ran the check and it does not hold | What you ran and what it printed |
| `stale` | The line changed or a later commit addressed it (GitHub marks these outdated) | Where the fix is, with the commit |
| `style` | Formatting, naming, keyword case: a linter's job | Which linter owns it |
| `open` | Not yet triaged | Leave empty; the payload script warns until every thread has a status |

A bot's `Nit:` is not automatically `style`; a nit about a real inconsistency can be
`confirmed`. A human's question is triaged like any other: answer it with evidence.

## Step 5: reply in the thread, never open a second one

```bash
python3 scripts/review_payload.py findings.json --format review --diff pr.diff \
    --prior prior.json --repo owner/repo --pr 42 --out payload.json
```

With `--prior`, the payload script:

- turns a finding of yours at a `confirmed` thread's line into a reply in that thread,
  with your evidence and "(Confirms @author)", and drops it from the new inline comments;
- queues a reply for every `refuted`, `stale`, and `style` thread carrying the note and
  "Resolving.", and lists those threads to resolve (REST cannot resolve a thread; use the
  GitHub UI or the GraphQL `resolveReviewThread` mutation);
- adds a "Prior comments" section to the report, one checkbox per thread, confirmed and
  open first since those still need the author;
- warns when a finding of yours sits at an `open` thread's line: triage the thread rather
  than open a second comment at the same place. `--strict` makes that fatal.

Replies are written as one small JSON file per thread beside the payload; the script prints
the review command and a loop that posts the replies.

## Eval for this principle

A worksheet with one thread carrying this machine's install id in its marker must flag it
`self`, sort it first, and the peek must say "1 of yours from round N". A findings file
with a `Needs fix:` at `fct_orders.sql:42` and a worksheet where a bot
thread at the same line is `confirmed` The payload must hold one fewer inline comment than
findings, one reply at that thread containing the finding's evidence, and a report line
for the thread marked "reply queued". The same worksheet with every thread `open` must
print a duplicate warning for that line and exit 2 under `--strict`.
