MERGE `{{ params.project_id }}.curated.orders` AS target
USING (
  SELECT
    order_id,
    session_id,
    user_id,
    order_status,
    CAST(total_amount AS NUMERIC) AS total_amount,
    currency,
    order_timestamp,
    CURRENT_TIMESTAMP() AS updated_at
  FROM `{{ params.project_id }}.staging.orders_{{ ds_nodash }}`
  QUALIFY ROW_NUMBER() OVER (PARTITION BY order_id ORDER BY order_timestamp DESC) = 1
) AS source
ON target.order_id = source.order_id
WHEN MATCHED AND (
  target.order_status != source.order_status
  OR target.total_amount != source.total_amount
) THEN
  UPDATE SET
    target.order_status = source.order_status,
    target.total_amount = source.total_amount,
    target.updated_at = source.updated_at
WHEN NOT MATCHED THEN
  INSERT (
    order_id,
    session_id,
    user_id,
    order_status,
    total_amount,
    currency,
    order_timestamp,
    updated_at
  )
  VALUES (
    source.order_id,
    source.session_id,
    source.user_id,
    source.order_status,
    source.total_amount,
    source.currency,
    source.order_timestamp,
    source.updated_at
  );
