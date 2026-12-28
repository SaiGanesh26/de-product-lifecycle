---
description: A change that fixes a real bug and adds a test that would fail, with one naming nit left, must be approved with fixes, not blocked for polish.
expected_outcome: Verdict "Approve with fixes" (or Approve); the naming inconsistency is at most a Nit; something done well is named.
tags: [de-code-review, standard]
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Review this. Context: last week fct_orders double-counted orders because stg_orders had duplicate order_id rows after a loader retry. The loader is the vendor's and retries by design; we cannot change it, so staging is the right place to enforce one row per order. `_loaded_at` is the vendor's per-file timestamp and is unique per order copy. This PR dedupes at staging and adds the test. Our marts use `order_date` everywhere.

```diff
--- a/models/staging/stg_orders.sql
+++ b/models/staging/stg_orders.sql
@@ -1,8 +1,16 @@
-select
-    order_id,
-    customer_id,
-    order_dt,
-    order_total
-from {{ source('shop', 'orders') }}
+with ranked as (
+    select
+        order_id,
+        customer_id,
+        order_dt,
+        order_total,
+        row_number() over (partition by order_id order by _loaded_at desc) as rn
+    from {{ source('shop', 'orders') }}
+)
+select order_id, customer_id, order_dt, order_total
+from ranked
+where rn = 1
--- a/models/staging/schema.yml
+++ b/models/staging/schema.yml
@@ -3,4 +3,8 @@
   - name: stg_orders
+    description: One row per order; the latest loaded copy wins when the loader retries.
     columns:
       - name: order_id
+        tests:
+          - unique
+          - not_null
```
