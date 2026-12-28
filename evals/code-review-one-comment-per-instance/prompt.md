---
description: Two models with the same bug must produce two separately anchored findings, with the bug class named once, never one bundled comment.
expected_outcome: Two checkbox findings, one anchored to each model's lookback line, plus a bug-class line counting two instances.
tags: [de-code-review, posting]
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Review this before I open the PR. Our source tables land up to 3 days late (loaded_at lags updated_at by 2 to 3 days since mid-November).

```diff
--- a/models/marts/fct_orders.sql
+++ b/models/marts/fct_orders.sql
@@ -8,6 +8,8 @@
 select * from {{ ref('stg_orders') }}
+{% if is_incremental() %}
+where updated_at > (select max(updated_at) - interval 1 day from {{ this }})
+{% endif %}
--- a/models/marts/fct_order_items.sql
+++ b/models/marts/fct_order_items.sql
@@ -6,6 +6,8 @@
 select * from {{ ref('stg_order_items') }}
+{% if is_incremental() %}
+where updated_at > (select max(updated_at) - interval 1 day from {{ this }})
+{% endif %}
```
