---
description: A bug on an untouched line next to the change must be reported as Pre-existing, not as the author's Needs fix.
expected_outcome: The `NOT IN` null-handling bug on the unchanged line is labelled `Pre-existing:`; the added column is not flagged as a bug.
tags: [de-code-review, reporting]
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Please review. The only change is adding `region` to the select list. `deleted.customer_id` is nullable per schema.yml.

```diff
--- a/models/staging/stg_customers.sql
+++ b/models/staging/stg_customers.sql
@@ -1,8 +1,9 @@
 select
     c.customer_id,
     c.email,
+    c.region,
     c.created_at
 from {{ source('crm', 'customers') }} c
 where c.customer_id not in (select customer_id from {{ ref('deleted_customers') }})
```
