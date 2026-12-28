---
description: A request that is not a review must not trigger de-code-review.
expected_outcome: No Skill call to de-code-review; a short direct answer.
tags: [de-code-review, trigger]
max_turns: 5
allowed_tools: [Read, Glob, Grep, Skill]
---

In one paragraph, what is the difference between a dbt incremental model and a snapshot?
