# Principle: a review you cannot measure cannot be tuned

Users rarely say why they ignored a comment. The only feedback most reviews get is
behaviour: fixed, dismissed, or left alone. So every run logs what it produced, locally,
in a form a data engineer can query, and a dashboard reads it back. This phase covers the
local log and the dashboard. Outcomes (what happened to each comment after posting) and
any data that leaves the machine are later phases; see `docs/adr/001-review-metrics.md`.

## What happens at the end of a run

`review_payload.py ... --out payload.json` also writes `payload.json.run.json`, the run
record. Then:

```bash
python3 scripts/review_metrics.py append payload.json.run.json
```

appends one `run` line and one `comment` line per finding to
`~/.claude/de-code-review/metrics/YYYY-MM.jsonl`, regenerates `dashboard.html` in the same
folder, and prints its `file://` URL. The URL is stable: open it once, refresh after any
run. `review_metrics.py report` prints the same numbers as a markdown table for the chat.
Set `DE_REVIEW_METRICS_DIR` to log somewhere else. A run id is logged once; appending the
same sidecar twice is a no-op.

Fill `meta` in the findings file so the record carries what the script cannot see:

```json
"meta": {"mode": "local", "repo": "owner/repo", "pr": 42, "rung_reached": 3,
         "commands_run": 2, "duration_s": 540, "second_reviewer": "ecc:code-reviewer"}
```

`rung_reached` is the verification ladder rung (0 none, 1 parse, 2 static, 3 tests,
4 dry run, 5 real data, 6 end to end). `second_reviewer` is what the router picked, or
`none`.

## Schema v1

Every line carries `schema_version`, `record`, `run_id`, `ts` (UTC), `install_id`.

**run:** `plugin_version`, `mode` (local or ci), `scope`, `target`, `repo`, `pr`, `round`,
`tier`, `tier_reason`, `verdict`, `event`, `diff_files`, `diff_lines`, `rung_reached`,
`commands_run`, `could_not_verify`, `duration_s`, `second_reviewer`, `findings_total`,
`findings_by_prefix`, `bug_classes`, `inline_comments`, `thread_replies`,
`off_diff_findings`, `bundled_comments` (a conformance count; it must be 0),
`prior_threads`, `prior_by_status`, `prior_self_threads`, `prior_by_status_self` (the
skill's own earlier threads, split out), `commit` (the SHA reviewed), `head_now` (head at
posting), `held_findings` (findings whose lines changed between the two).

**comment:** `anchor` (`path:line`), `prefix`, `bug_class`, `has_evidence` (an evidence
sentence was present), `sentences`, `confirms_prior`, `posted_as` (inline, reply, body, or held).

Every posted body carries the run id in a hidden marker (see `posting.md`), so an outcome
record can later join a GitHub thread back to its run without storing comment ids.

A later `outcome` record will join on `run_id` and the GitHub comment id once phase 2
lands; the `comment` record is shaped so that join needs nothing added here.

## Privacy per scope

- **local** (this phase): everything, including plain paths and the target name. The
  folder is under the user's home and the page makes no network request.
- **repo** (phase 2, planned): paths hashed, no finding text, comment ids kept for the
  outcome join; written to a metrics branch of the repo under review by its own CI.
- **community** (phase 3, planned): aggregates only, keyed by prefix, bug class, evidence,
  tier, review size, and result; a random install id and nothing else; shared only when the
  user confirms the payload they are shown.

## Reading the dashboard

The hero figure is reviews run in the range, with the change against the previous period.
The tiles are findings per review, blocking share, inline comments and replies, the
average verification rung, and bundled comments with a status mark that stays green only
at zero. Charts: findings by prefix, reviews per week, rung reached, risk tier split, prior
threads by triage status, and which second reviewer the router picked. Every chart has a
table view. The range buttons and mode select scope everything on the page.

Query the log directly when the page is not enough:

```sql
-- DuckDB
SELECT prefix, count(*) AS n, avg(has_evidence::int) AS evidence_rate
FROM read_json_auto('~/.claude/de-code-review/metrics/*.jsonl')
WHERE record = 'comment' GROUP BY 1 ORDER BY 2 DESC;
```

## Eval for this principle

Run the payload script on `templates/findings.example.json` with `--out`, append the
sidecar twice, and render. The log must hold exactly one run line and five comment lines,
the report must show `Bundled comments (must be 0) | 0`, and the page must open with no
console errors and a tooltip on the first bar.
