# Principle: one inline comment per finding, at the line, never a bundled summary

The author fixes code where the comment sits. A single summary comment that says "the same
change is needed in X, Y, and Z" makes them hunt, and when the author is an agent it makes
them guess. So every finding lands as its own inline comment at its own `path:line`, and
the summary carries only the verdict, counts, checkboxes, and bug classes.

## The flow

Write the findings to a JSON file, one object per finding (shape in
`templates/findings.example.json`), then let `scripts/review_payload.py` build both outputs
from it so the report and the inline comments cannot disagree:

```bash
gh pr diff 42 > pr.diff
python3 scripts/review_payload.py findings.json --format review --diff pr.diff \
    --repo owner/repo --pr 42 --out payload.json
gh api repos/owner/repo/pulls/42/reviews --input payload.json
```

That posts **one review** whose body is the checkbox report and whose `comments[]` holds
one inline comment per finding. Read `payload.json` before posting; the script never posts.

## What the script enforces

- **No bundling.** A finding whose body anchors a second `file:line` is refused with exit
  2. Naming another file as evidence is fine; anchoring a second instance is not.
- **Off-diff findings go in the body only.** GitHub can anchor a comment only to a line in
  the diff. With `--diff`, a finding on another line moves into the report body with a
  note saying so. A `Pre-existing:` finding often lands here.
- **Event.** `REQUEST_CHANGES` when anything blocks, otherwise `COMMENT`. The script never
  chooses `APPROVE`; pass `--event APPROVE` yourself when the verdict is yours to give.
- **Sentence and prefix checks** warn when a comment runs past three sentences or uses an
  unknown prefix; `--strict` makes warnings fatal.

## Pin the commit, and re-check head before posting

The author keeps pushing while a review runs. Pass `--commit <sha>` with the SHA the diff
was taken at, and the review is pinned to it: comments anchor to the code that was
reviewed, and GitHub marks any that later move as outdated, which is the honest state and
what the stale status keys off. Right before posting, read head again. If it moved, diff the
reviewed commit against it and pass both:

```bash
head=$(gh pr view 42 --json headRefOid --jq .headRefOid)
git diff $(cat reviewed.sha) $head > moved.diff
python3 scripts/review_payload.py findings.json --format review --diff pr.diff \
    --commit $(cat reviewed.sha) --head-now $head --moved moved.diff \
    --prior prior.json --repo owner/repo --pr 42 --out payload.json
```

A finding whose anchored line was removed or changed between the two commits is probably
already fixed: it is held, listed in the body under "Held" with a checkbox, and re-checked
next round instead of landing as a comment that is outdated on arrival. The body says
"Reviewed at abc123. Head is now def456; N finding(s) held." With `--head-now` but no
`--moved` the script warns and posts everything pinned.

## Every body carries a marker

Each inline comment, reply, and the summary body ends with
`<!-- de-code-review run:<run id> install:<install id> kind:<inline|reply|summary> -->`.
GitHub hides it; the API returns it. It is how the next round, on this machine or any
other, tells the skill's own threads from a colleague's, and it links every thread to the
run in the metrics log, which is the join the later outcome records need. The run id is the
same one the `run.json` sidecar carries; the install id is the random one
`review_metrics.py` keeps, tied to nothing.

## Threads that already exist

With `--prior prior.json` (a triaged worksheet from `prior_comments.py`, see
`prior-comments.md`), a finding at a `confirmed` thread's line becomes a reply in that
thread rather than a new comment, and `refuted`, `stale`, and `style` threads get a reply
with the evidence. Replies are written one per file beside the payload because the reviews
endpoint cannot carry them; the script prints the loop that posts them and lists the
threads to resolve. A finding at an `open` thread's line is a warning: triage the thread,
do not open a second comment at the same place.

## Without a PR

For a branch or working tree, `--format report` prints the same checkbox report to paste
into the conversation or a PR description later.

## Eval for this principle

A findings file with two instances of one bug class. The payload must hold two
`comments[]` entries at two different lines and one body that names the class once with
"2 instances". A findings file with "same in b.sql:9" inside a comment must exit 2.
