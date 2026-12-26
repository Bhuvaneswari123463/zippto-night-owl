-- Q01 | Clean delivered orders across all 16 weeks
SELECT COUNT(*) AS delivered_orders FROM orders;

-- Q02 | Net GMV by city since launch
SELECT city, ROUND(SUM(net_gmv),2) AS net_gmv_inr
FROM orders WHERE since_launch=1 GROUP BY city ORDER BY net_gmv_inr DESC;

-- Q03 | Night share of orders since launch
SELECT ROUND(100.0*AVG(CASE WHEN band='Night' THEN 1.0 ELSE 0 END),4) AS night_share_pct
FROM orders WHERE since_launch=1;

-- Q04 | Gross AOV by band
SELECT band, ROUND(AVG(gmv),2) AS aov_inr
FROM orders WHERE since_launch=1 GROUP BY band ORDER BY band DESC;

-- Q05 | On-time percentage by band
SELECT band, ROUND(100.0*AVG(on_time),4) AS on_time_pct
FROM orders WHERE since_launch=1 GROUP BY band ORDER BY band DESC;

-- Q06 | Fully loaded contribution per order (fixed ledger allocated)
SELECT band, ROUND(SUM(cm)/COUNT(*),2) AS cm_per_order_inr
FROM orders WHERE since_launch=1 GROUP BY band ORDER BY band DESC;

-- Q07 | Lowest night contribution per order
SELECT city, ROUND(SUM(cm)/COUNT(*),2) AS cm_per_order_inr
FROM orders WHERE since_launch=1 AND band='Night'
GROUP BY city ORDER BY cm_per_order_inr LIMIT 1;

-- Q08 | Night repeat rate among night customers
WITH per_customer AS (
  SELECT customer_id, COUNT(*) AS n FROM orders
  WHERE since_launch=1 AND band='Night' GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers, SUM(n>=2) AS repeat_customers,
ROUND(100.0*AVG(n>=2),4) AS repeat_rate_pct FROM per_customer;

-- Q09 | Refund rate (value, not event count)
SELECT band, ROUND(100.0*SUM(refund)/SUM(gmv),4) AS refund_rate_pct
FROM orders WHERE since_launch=1 GROUP BY band ORDER BY band DESC;

-- Q10 | All duplicate event rows removed, including non-identical formatting replicas
SELECT CAST(value AS INTEGER) AS duplicate_rows_removed FROM audit
WHERE metric='duplicate_rows_removed';

-- Q11 | Raw rows stamped in UTC (before any cleaning)
SELECT CAST(value AS INTEGER) AS raw_utc_rows FROM audit WHERE metric='raw_utc';

-- Q12 | ITT frequency and relative lift; include every assigned user
WITH counts AS (
 SELECT customer_id, COUNT(*) AS n FROM orders WHERE since_launch=1 AND band='Night' GROUP BY customer_id
), rates AS (
 SELECT experiment_group, COUNT(*) AS users, SUM(COALESCE(n,0)) AS night_orders,
 AVG(COALESCE(n,0)*1.0) AS orders_per_user
 FROM assigned_users LEFT JOIN counts USING(customer_id) GROUP BY experiment_group
)
SELECT experiment_group, users, night_orders, ROUND(orders_per_user,6) AS orders_per_user,
 CASE WHEN experiment_group='free_delivery' THEN
 ROUND(100.0*(orders_per_user/(SELECT orders_per_user FROM rates WHERE experiment_group='control')-1),4)
 ELSE NULL END AS lift_pct FROM rates ORDER BY experiment_group DESC;
