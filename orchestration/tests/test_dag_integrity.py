import ast
import re
from pathlib import Path

DAGS_DIR = Path("orchestration/dags")


def test_dag_files_have_valid_python_syntax():
    dag_files = list(DAGS_DIR.rglob("*.py"))
    assert len(dag_files) > 0, "No DAG files found"
    for dag_file in dag_files:
        source = dag_file.read_text(encoding="utf-8")
        ast.parse(source, filename=str(dag_file))


def test_sql_includes_exist_and_are_non_empty():
    dag_source = (DAGS_DIR / "ecommerce_reconciliation_dag.py").read_text(encoding="utf-8")
    included_paths = re.findall(r"\{%\s*include\s+'([^']+)'\s*%\}", dag_source)
    assert len(included_paths) == 3, f"Expected 3 SQL includes, found {included_paths}"

    for rel_path in included_paths:
        sql_file = Path("orchestration") / rel_path
        assert sql_file.exists(), f"Missing SQL file referenced by DAG: {sql_file}"
        assert len(sql_file.read_text(encoding="utf-8").strip()) > 20
