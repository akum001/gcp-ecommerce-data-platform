import os
from datetime import datetime, timedelta

from airflow.decorators import dag
from airflow.providers.google.cloud.operators.bigquery import (
    BigQueryCheckOperator,
    BigQueryInsertJobOperator,
)
from airflow.providers.google.cloud.operators.dataflow import DataflowStartFlexTemplateOperator
from airflow.providers.google.cloud.sensors.gcs import GCSObjectsWithPrefixExistenceSensor
from airflow.providers.google.cloud.transfers.gcs_to_gcs import GCSToGCSOperator
from common.callbacks import task_failure_alert

ENV = os.getenv("ENV", "dev")
PROJECT_ID = os.getenv("DATA_PLATFORM_PROJECT") or os.getenv("GCP_PROJECT", "local-dev-project")
REGION = os.getenv("GCP_REGION", "asia-south1")

LANDING_BUCKET = f"{PROJECT_ID}-{ENV}-landing"
ARCHIVE_BUCKET = f"{PROJECT_ID}-{ENV}-archive"
DLQ_BUCKET = f"{PROJECT_ID}-{ENV}-dlq"
ARTIFACTS_BUCKET = f"{PROJECT_ID}-{ENV}-artifacts"
TEMP_BUCKET = f"{PROJECT_ID}-{ENV}-temp"
DATAFLOW_SA = f"sa-dataflow-{ENV}@{PROJECT_ID}.iam.gserviceaccount.com"

DEFAULT_ARGS = {
    "owner": "data-engineering",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=3),
    "on_failure_callback": task_failure_alert,
}


@dag(
    dag_id="ecommerce_daily_reconciliation",
    description=(
        "Ingests daily orders via Dataflow Flex Template, runs DQ checks, "
        "merges curated orders, and reconciles with streaming clickstream."
    ),
    schedule="0 2 * * *",
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    default_args=DEFAULT_ARGS,
    template_searchpath=["/home/airflow/gcs/dags"],
    tags=["ecommerce", "batch-reconciliation", "composer3"],
)
def ecommerce_reconciliation_pipeline():
    # 1. Wait for daily order batch file in GCS without holding a worker slot
    wait_for_orders_file = GCSObjectsWithPrefixExistenceSensor(
        task_id="wait_for_orders_file",
        bucket=LANDING_BUCKET,
        prefix="orders/{{ ds }}/",
        deferrable=True,
        poke_interval=60,
        timeout=3600,
    )

    # 2. Run Batch Dataflow Flex Template to load staging.orders_YYYYMMDD + DLQ
    ingest_orders_dataflow = DataflowStartFlexTemplateOperator(
        task_id="ingest_orders_dataflow",
        project_id=PROJECT_ID,
        location=REGION,
        body={
            "launchParameter": {
                "jobName": "orders-batch-{{ ds_nodash }}-{{ ts_nodash | lower }}",
                "containerSpecGcsPath": f"gs://{ARTIFACTS_BUCKET}/templates/orders_batch.json",
                "parameters": {
                    "input_path": f"gs://{LANDING_BUCKET}/orders/{{{{ ds }}}}/*.csv",
                    "output_table": f"{PROJECT_ID}:staging.orders_{{{{ ds_nodash }}}}",
                    "dlq_path": f"gs://{DLQ_BUCKET}/orders/{{{{ ds }}}}/rejected",
                },
                "environment": {
                    "serviceAccountEmail": DATAFLOW_SA,
                    "tempLocation": f"gs://{TEMP_BUCKET}/batch-temp",
                    "stagingLocation": f"gs://{TEMP_BUCKET}/batch-staging",
                    "maxWorkers": 2,
                    "sdkContainerImage": (
                        f"{REGION}-docker.pkg.dev/{PROJECT_ID}/"
                        "data-platform-repo/orders-batch:latest"
                    ),
                    "machineType": "e2-standard-2",
                },
            }
        },
    )

    # 3. Validate staging data quality before touching curated tables
    run_staging_dq_checks = BigQueryInsertJobOperator(
        task_id="run_staging_dq_checks",
        location=REGION,
        configuration={
            "query": {
                "query": "{% include 'sql/dq_checks.sql' %}",
                "useLegacySql": False,
            }
        },
        params={"project_id": PROJECT_ID},
    )

    # 4. Idempotent MERGE into curated.orders
    merge_curated_orders = BigQueryInsertJobOperator(
        task_id="merge_curated_orders",
        location=REGION,
        configuration={
            "query": {
                "query": "{% include 'sql/merge_curated_orders.sql' %}",
                "useLegacySql": False,
            }
        },
        params={"project_id": PROJECT_ID},
    )

    # 5. Reconcile curated.orders against streaming raw.clickstream_events
    build_conversion_mart = BigQueryInsertJobOperator(
        task_id="build_conversion_mart",
        location=REGION,
        configuration={
            "query": {
                "query": "{% include 'sql/build_conversion_mart.sql' %}",
                "useLegacySql": False,
            }
        },
        params={"project_id": PROJECT_ID},
    )

    # 6. Post-reconciliation mart & curated data quality gate
    verify_mart_reconciliation_dq = BigQueryCheckOperator(
        task_id="verify_mart_reconciliation_dq",
        sql="{% include 'sql/mart_dq_checks.sql' %}",
        use_legacy_sql=False,
        location=REGION,
        params={"project_id": PROJECT_ID},
    )

    # 7. Archive processed raw CSV files so re-runs stay clean
    archive_raw_orders = GCSToGCSOperator(
        task_id="archive_raw_orders",
        source_bucket=LANDING_BUCKET,
        source_object="orders/{{ ds }}/*.csv",
        destination_bucket=ARCHIVE_BUCKET,
        destination_object="orders/{{ ds }}/",
        move_object=True,
    )

    # 8. Drop ephemeral staging table (runs even if downstream tasks fail)
    cleanup_staging_table = BigQueryInsertJobOperator(
        task_id="cleanup_staging_table",
        location=REGION,
        trigger_rule="all_done",
        configuration={
            "query": {
                "query": f"DROP TABLE IF EXISTS `{PROJECT_ID}.staging.orders_{{{{ ds_nodash }}}}`;",
                "useLegacySql": False,
            }
        },
    )

    (
        wait_for_orders_file
        >> ingest_orders_dataflow
        >> run_staging_dq_checks
        >> merge_curated_orders
        >> build_conversion_mart
        >> verify_mart_reconciliation_dq
        >> archive_raw_orders
        >> cleanup_staging_table
    )


ecommerce_reconciliation_pipeline()
