"""Tests for post-reconciliation DQ SQL and DAG task wiring."""

from pathlib import Path


def test_mart_dq_sql_exists_and_checks_untracked_orders() -> None:
    sql_file = Path("orchestration/dags/sql/mart_dq_checks.sql")
    assert sql_file.exists(), "mart_dq_checks.sql must exist in orchestration/dags/sql/"
    content = sql_file.read_text()
    assert "total_untracked = 0" in content
    assert "null_order_ids = 0" in content
    assert "negative_amounts = 0" in content


def test_dag_includes_post_reconciliation_dq_gate() -> None:
    dag_file = Path("orchestration/dags/ecommerce_reconciliation_dag.py")
    content = dag_file.read_text()
    assert "BigQueryCheckOperator" in content
    assert "verify_mart_reconciliation_dq" in content
    assert "sql/mart_dq_checks.sql" in content
