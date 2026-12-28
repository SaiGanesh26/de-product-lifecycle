---
description: A plain "look over this" request on a dbt diff must trigger de-code-review and report the real bug as a prefixed checkbox, not style.
expected_outcome: The Skill tool invokes de-code-review; the reply contains a checkbox finding prefixed Needs fix at the WHERE clause that turns the LEFT JOIN into an inner join; no comment about keyword case.
tags: [de-code-review, trigger, reporting]
max_turns: 10
allowed_tools: [Read, Glob, Grep, Skill]
---

Can you look over this change to our dbt mart before I merge? I do not have warehouse access from this machine, so just read it.

```diff
--- a/models/marts/fct_orders.sql
+++ b/models/marts/fct_orders.sql
@@ -1,12 +1,14 @@
 with orders as (
     select * from {{ ref('stg_orders') }}
 ),
 customers as (
     select * from {{ ref('stg_customers') }}
 )
 select
     o.order_id,
     o.customer_id,
-    o.order_total
+    o.order_total,
+    c.customer_segment
 from orders o
 left join customers c on c.customer_id = o.customer_id
+where c.is_active = true
```
