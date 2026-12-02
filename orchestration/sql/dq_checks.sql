DECLARE row_count INT64;
DECLARE null_session_count INT64;

SET row_count = (
  SELECT COUNT(*)
  FROM `{{ params.project_id }}.staging.orders_{{ ds_nodash }}`
);

SET null_session_count = (
  SELECT COUNT(*)
  FROM `{{ params.project_id }}.staging.orders_{{ ds_nodash }}`
  WHERE session_id IS NULL OR order_id IS NULL
);

IF row_count = 0 THEN
  RAISE USING MESSAGE = 'DQ FAILED: Staging table orders_{{ ds_nodash }} has 0 rows.';
END IF;

IF null_session_count > 0 THEN
  RAISE USING MESSAGE = FORMAT('DQ FAILED: Found %d rows with NULL order_id or session_id.', null_session_count);
END IF;
