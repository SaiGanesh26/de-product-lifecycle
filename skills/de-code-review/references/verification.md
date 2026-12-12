# Principle: never be your own judge

Reading a diff and concluding it looks fine is the model judging itself. Insist on an
outside judge: a compiler, a test suite, a dry run, a row-count comparison. If a tool can
answer a question, run the tool. Only when nothing runnable exists do you fall back to
reasoning, and then you say so in the report. A finding backed by a command and its output
is worth ten backed by a hunch.

## The verification ladder

Climb as far as the repo allows, record the exact command and its output as evidence, and
report where you had to stop. Each rung is cheap relative to the one above it.

1. **Parse and compile.** `dbt parse`, `dbt compile --select state:modified+`,
   `python -m py_compile`, `sqlfluff lint`, `terraform validate`,
   `airflow dags list-import-errors`, or import the DAG module in a shell. The cheapest
   proof that the change at least loads.
2. **Static and type checks.** `mypy`, `ruff`, the project's own linters. Hook into the
   existing `pre-commit` config rather than inventing checks.
3. **Existing tests.** Run the suite, or the subset touching changed paths. For dbt:
   `dbt test --select state:modified+`. Read failures; do not just count them.
4. **Dry runs and plans.** `EXPLAIN` / `EXPLAIN ANALYZE`, `bq query --dry_run` for scan
   bytes, `terraform plan`, `dbt run --empty`, `spark-submit` against a sample. Cost and
   blast radius show up here, before anything is written.
5. **Execute on real or representative data.** Run the changed model or function against
   a dev schema or a sampled slice, then compare before and after: row counts, distinct
   counts on the grain keys, sums on key measures, min and max on dates. The `de-verify`
   skill produces this block. A transformation change with no before/after comparison is
   unverified by definition.
6. **End to end.** Trigger the DAG in a dev environment, or run the pipeline on one
   partition, and look at the output table.

Run the expensive rungs in a subagent or test runner while you read the diff.

## Checking the author's proof

The PR may carry proof already: test output, a screenshot, a row-count diff. Check it
against what the diff actually touches. A green test run proves nothing if no test covers
the changed join. Proof that does not cover the change is reported as a `Question:`.

## What "could not verify" means

Anything you could not run is an open question in the report, never "looks fine". Write it
as a checkbox under "What I verified" with the reason it matters: `- [ ] Could not verify:
row counts before vs after, no warehouse credentials here`. If the unverified check decides
the verdict, the verdict is `Question:` territory, not an approval.

## Eval for this principle

A review where the model approves a change that `dbt test` would have failed. The skill
passes when the report shows the test command, its output, and a `Needs fix:` at the line.
