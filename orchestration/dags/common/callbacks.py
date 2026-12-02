import logging

logger = logging.getLogger(__name__)


def task_failure_alert(context: dict) -> None:
    """Structured failure callback for Cloud Logging / Slack webhook integration."""
    ti = context.get("task_instance")
    dag_id = ti.dag_id if ti else "unknown_dag"
    task_id = ti.task_id if ti else "unknown_task"
    run_id = context.get("run_id", "unknown_run")
    log_url = ti.log_url if ti else ""
    exception = context.get("exception")

    logger.error(
        "COMPOSER_TASK_FAILURE | dag_id=%s | task_id=%s | run_id=%s | error=%s | log_url=%s",
        dag_id,
        task_id,
        run_id,
        exception,
        log_url,
    )
