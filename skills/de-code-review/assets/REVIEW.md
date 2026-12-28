# REVIEW.md

Project-specific tuning for automated and agent code review. Keep this short; it is
loaded into every review. Edit the bracketed parts, then delete this paragraph.

## What failure means here

- [Numbers in `marts/finance/*` must tie out to the ledger. Any change there is High tier.]
- [Documentation and column descriptions must not lie about what a column contains.]
- [A DAG that silently produces stale data is worse than one that fails loudly.]
- [Config must not route dev runs at prod targets.]

## Always High tier

- `[dags/**]` schedule or dependency changes
- `[models/marts/finance/**]`
- Any migration that drops, renames, or retypes a column
- `.github/workflows/**`, `[terraform/**]`

## Ignore

- `[docs/**]`, `[notebooks/scratch/**]`, generated files `[target/**, dbt_packages/**]`
- Formatting and naming: owned by `[sqlfluff / ruff]`, do not comment on them.

## Reporting rules

- Every finding anchors to `path:line`. No guessed filenames.
- Prefix each finding: `Needs fix:`, `Needs change:`, `Needs human:` (blocking); `Question:`, `Suggestion:`, `Nit:`, `FYI:`, `Pre-existing:` (non-blocking). Three sentences max: claim, evidence, fix.
- Approve once the change definitely improves the system, even if imperfect; approve with
  fixes when what remains is minor or optional, and say so. Facts beat opinions; this file
  and the linter config beat taste; otherwise match the surrounding code.
- Give a concrete failure scenario and a way to verify it.
- One inline comment per instance at its own line. Never bundle "same change in X, Y, Z"
  into one comment; name the bug class once in the summary instead.
- Open with a summary: finding counts, or an explicit "No issues found." Every finding in
  the summary is a `- [ ]` checkbox, blocking ones first.
- Do not re-report findings from earlier rounds. After three rounds, recommend rethinking
  the approach instead of adding findings.
- Comments already on the PR are triaged after your own pass, never read before it: reply
  in the existing thread with evidence (confirmed, refuted, stale, or style), never open a
  second thread at the same line.

## Known noisy areas (do not flag)

- [`legacy/**` has known null handling issues tracked in TICKET-123; report as
  Pre-existing only if the diff touches them.]
