# ADR-001: Metrics for de-code-review runs

**Status:** Phase 1 accepted and built; phases 2 and 3 proposed, pending the owner's digging
**Date:** 2026-12-16
**Deciders:** plugin owner

## Context

The skill had no feedback loop. It could not answer how often a `Needs fix:` gets fixed, how
many rounds a PR takes, or whether a change to the comment format cut noise. Users rarely
explain why they ignore a comment, so the signal has to come from behaviour. Two run modes
exist, a developer running the skill locally and an agent running it in CI on PR open and
each push, and both should log. The first proposal was a `data/` folder in the plugin repo as
the global store.

Forces: a review run sees paths, finding text, and code from the repo under review, so
metrics from many adopters landing in one public repo would leak; every adopter's CI would
need push rights to the plugin repo; many writers appending to one git file conflict, and
data commits to `main` would trigger plugin updates; the metrics that matter (fixed, dismissed,
ignored, reverted) are known days after the run; the plugin is stdlib Python with scripts
that never do anything destructive.

## Decision

Three scopes, one schema, one choke point, built in three phases.

- **Local (phase 1, built).** `review_payload.py` writes a `run.json` sidecar. `review_metrics.py
  append` logs one run line and one comment line per finding to
  `~/.claude/de-code-review/metrics/YYYY-MM.jsonl` and regenerates a single-file HTML
  dashboard at a fixed path, so the `file://` URL never changes. The page embeds its data and
  uses inline SVG only. `report` prints a markdown KPI table.
- **Repo (phase 2, proposed).** In CI the same record, with paths hashed and no finding text,
  is appended under `.de-review/metrics/` in the repo under review, committed by the workflow
  bot to a `de-review-metrics` branch and uploaded as an artifact. A job on PR close appends
  an outcome record per posted comment: fixed (anchored lines changed after the review
  commit, or resolved after such a commit), dismissed (author replied and resolved without a
  change), ignored (no reply, no change, open at merge or resolved in bulk at merge). An
  optional scheduled job marks reverts within fourteen days.
- **Community (phase 3, proposed).** `review_metrics.py share` builds a monthly aggregate keyed
  by prefix, bug class, evidence present, tier, review-size bucket, and result, shows it in
  full, and on confirmation opens an issue on the plugin repo. A plugin-repo workflow parses
  labelled issues into `data/community/YYYY-MM.jsonl` and closes them. Nobody needs push
  access; the plugin repo's own workflow is the only writer. A random install id, generated
  once per machine and tied to nothing, deduplicates repeat shares.

The plugin repo holds the schema, the scripts, the workflow template, its own dogfood data,
and community aggregates. It never receives another repo's raw records.

## Options considered

**A. Data folder in the plugin repo, written by every CI run.** One place to look. Fails on
privacy, access, and git as a multi-writer sink. Rejected.

**B. Three scopes, JSON Lines, metrics branch in the reviewed repo, opt-in aggregates
(chosen).** No new infrastructure; each repo owns its data; the plugin repo stays a plugin.
"Global" is the aggregate view by category, which is the view needed to see which prefix,
comment shape, or bug class is ignored and why.

**C. External sink (warehouse table, Sheets) from both modes.** Real dashboards and
cross-repo aggregation inside one organisation, at the cost of credentials and a dependency.
Right as a later `--sink`, not as the default; the JSON Lines log is the seam for it.

## Decisions taken with phase 1

1. Install id: a random UUID stored locally, never tied to identity.
2. Community shares, when they come, are confirmed each time by showing the payload.
3. The CI template will target `anthropics/claude-code-action` with a plugin install step.
4. Outcomes are classified at PR close; reverts by a separate fourteen-day scheduled job.
5. This record lives at `docs/adr/` and is amended as each phase lands.

## Amendment, 2026-12-16: the thread-to-run join

Every body the payload script posts now ends with a hidden marker carrying the run id and
the machine's install id. Phase 2's outcome records can therefore join a GitHub thread back
to its run through the marker alone, so the repo scope no longer needs to store comment ids,
and the privacy table for that scope loses its one identifier.

## Consequences

Easier: tuning `REVIEW.md` from acceptance rates once phase 2 lands, proving a skill change
with before and after numbers, and feeding real escaped bugs into the evals. Harder: two
workflow jobs to maintain, a privacy filter to keep honest, a metrics branch to know about.
Revisit: a warehouse sink once two or more repos use this; whether acceptance per prefix
should feed the router's pinning suggestion.

## Action items

1. [x] Schema v1 for run and comment records, privacy rules per scope, in `skills/de-code-review/references/metrics.md`.
2. [x] `review_payload.py` writes the `run.json` sidecar.
3. [x] `review_metrics.py` with `append`, `report`, `dashboard`; single-file HTML dashboard template.
4. [ ] Phase 2: outcome job, workflow template, metrics branch, dogfood on this repo.
5. [ ] Phase 3: `share`, plugin-repo ingest workflow, `data/community/`, `report --community`.
