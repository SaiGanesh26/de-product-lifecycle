# Evals

Cases for `claude plugin eval` (Claude Code 2.1.269 or later). Each directory is one case:
`prompt.md` carries the case fields in frontmatter and the prompt in the body; `graders/*.md`
carry one grader each. Every run calls the model with your credentials, so start small:

```bash
claude plugin eval . --runs 1 --max-cost-usd 2 --no-publish
claude plugin eval . --case 'code-review-*' --runs 3
```

Each case runs with the plugin and without it; the report shows the delta. Results land in
`evals/results/` (ignored by git) as `aggregate-result.json` and `report.html`.

| Case | Principle it tests | Graders |
|---|---|---|
| `code-review-fires-and-prefixes` | triggers on "look over this"; real bug as a prefixed checkbox; unverified stays a question | skill fired, regex, llm |
| `code-review-one-comment-per-instance` | one finding per instance, bug class named once | skill fired, llm |
| `code-review-needs-human-on-workflow` | CI workflow change forces Needs human | skill fired, regex, llm |
| `code-review-pre-existing-labelled` | untouched-line bug is Pre-existing, not blamed | skill fired, llm |
| `code-review-does-not-fire-unrelated` | a non-review question does not trigger the skill | tool_used min 0 max 0 |
| `code-review-approves-imperfect-improvement` | approve what improves the system; a nit never blocks; name what was done well | skill fired, regex, llm |

Deterministic checks on the skill's scripts (payload shape, held findings, self threads, the
metrics log) are not evals; run `python3 skills/de-code-review/scripts/selfcheck.py`.

The skill-creator plugin's `evals/evals.json` is a different, non-interchangeable format and is
not used here.
