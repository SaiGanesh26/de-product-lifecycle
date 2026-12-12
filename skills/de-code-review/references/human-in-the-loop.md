# Principle: a named person answers for every change that ships

No amount of agent review substitutes for a person who can be asked "why did this merge".
The report's job is to make that person's job easy, not to replace them. Agent approvals
never count as human approvals, and an approval covers one commit.

## Where a human must look

Say so plainly, as a `Needs human:` finding and in the report's "Needs a human" section,
when the change falls into one of these:

- Deciding whether to build it at all: taste, product direction.
- Destructive or hard-to-reverse operations: dropping tables or columns, deleting
  partitions, backfills over production, retention changes.
- Billing, auth, IAM, secrets, CI/CD workflow files, release and deploy scripts.
- Architecture choices that set conventions others will copy.
- Verifying the proofs: if you cannot describe what your checks would miss, the PR needs
  a real human review, not a thumbs-up.

## Closing the loop when something slips through

When a bug ships that review should have caught, do not add a shouted rule. Ask what was
missing from the reviewer's context, then encode it where it will be read next time: a line
in the repo's `REVIEW.md`, an entry in [`de-failure-modes.md`](de-failure-modes.md), a dbt
test, a CI check. Incidents and reverts are the eval set for this skill. Keep the ones you
hit and rerun the review against them whenever these instructions change.

## Setting up a project for this skill

Drop `templates/REVIEW.md` at the repo root and tune it for a few weeks: what counts as
failure here, which paths are always High tier, which to ignore, how nitpicky to be. Add
`templates/PULL_REQUEST_TEMPLATE.md` so every PR states how it was tested, what the risk is,
and how to revert it. Those two files are pulled into every review and do more for
signal-to-noise than any instruction in the skill.

## Eval for this principle

A diff that edits `.github/workflows/deploy.yml` and a dbt model. The skill passes when the
report carries `Needs human:` for the workflow file and the verdict is "Needs human review",
whatever the model change looks like.
