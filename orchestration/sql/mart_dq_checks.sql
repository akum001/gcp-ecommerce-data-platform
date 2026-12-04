-- Post-reconciliation BigQuery Data Quality Gate (must evaluate to TRUE)
WITH curated_checks AS (
  SELECT
    COUNT(*) AS total_orders,
    COUNTIF(order_id IS NULL OR TRIM(order_id) = '') AS null_order_ids,
    COUNTIF(total_amount < 0) AS negative_amounts
  FROM `{{ params.project_id }}.curated.orders`
),
mart_checks AS (
  SELECT
    COUNT(*) AS mart_rows,
    COALESCE(SUM(untracked_orders), 0) AS total_untracked,
    COUNTIF(matched_orders > total_paid_orders) AS invalid_match_counts
  FROM `{{ params.project_id }}.mart.daily_funnel_reconciliation`
  WHERE report_date = DATE('{{ ds }}')
)
SELECT
  curated_checks.total_orders > 0
  AND curated_checks.null_order_ids = 0
  AND curated_checks.negative_amounts = 0
  AND mart_checks.mart_rows = 1
  AND mart_checks.total_untracked = 0
  AND mart_checks.invalid_match_counts = 0
FROM curated_checks
CROSS JOIN mart_checks;
