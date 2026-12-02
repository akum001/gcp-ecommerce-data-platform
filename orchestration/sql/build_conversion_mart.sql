CREATE TABLE IF NOT EXISTS `{{ params.project_id }}.mart.daily_funnel_reconciliation` (
  report_date DATE NOT NULL,
  total_sessions INT64,
  sessions_with_cart INT64,
  sessions_with_checkout_start INT64,
  sessions_with_checkout_complete INT64,
  total_paid_orders INT64,
  matched_orders INT64,
  untracked_orders INT64,
  gross_paid_revenue NUMERIC,
  reconciled_at TIMESTAMP
)
PARTITION BY report_date;

DELETE FROM `{{ params.project_id }}.mart.daily_funnel_reconciliation`
WHERE report_date = DATE('{{ ds }}');

INSERT INTO `{{ params.project_id }}.mart.daily_funnel_reconciliation`
WITH daily_clickstream AS (
  SELECT
    session_id,
    LOGICAL_OR(event_type = 'add_to_cart') AS has_cart,
    LOGICAL_OR(event_type = 'checkout_start') AS has_checkout_start,
    LOGICAL_OR(event_type = 'checkout_complete') AS has_checkout_complete
  FROM `{{ params.project_id }}.raw.clickstream_events`
  WHERE DATE(event_timestamp) = DATE('{{ ds }}')
  GROUP BY session_id
),
daily_orders AS (
  SELECT
    order_id,
    session_id,
    total_amount
  FROM `{{ params.project_id }}.curated.orders`
  WHERE DATE(order_timestamp) = DATE('{{ ds }}')
    AND order_status = 'PAID'
)
SELECT
  DATE('{{ ds }}') AS report_date,
  COUNT(DISTINCT c.session_id) AS total_sessions,
  COUNTIF(c.has_cart) AS sessions_with_cart,
  COUNTIF(c.has_checkout_start) AS sessions_with_checkout_start,
  COUNTIF(c.has_checkout_complete) AS sessions_with_checkout_complete,
  COUNT(DISTINCT o.order_id) AS total_paid_orders,
  COUNT(DISTINCT CASE WHEN c.session_id IS NOT NULL THEN o.order_id END) AS matched_orders,
  COUNT(DISTINCT CASE WHEN c.session_id IS NULL THEN o.order_id END) AS untracked_orders,
  COALESCE(SUM(o.total_amount), 0) AS gross_paid_revenue,
  CURRENT_TIMESTAMP() AS reconciled_at
FROM daily_clickstream c
FULL OUTER JOIN daily_orders o
  ON c.session_id = o.session_id;
