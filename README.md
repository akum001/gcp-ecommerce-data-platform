# GCP E-Commerce Data Platform

[![CI/CD](https://github.com/akum001/gcp-ecommerce-data-platform/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/akum001/gcp-ecommerce-data-platform/actions/workflows/ci-cd.yml)

End-to-end **streaming clickstream + daily batch order reconciliation platform** on Google Cloud Platform (`asia-south1`).

## Architecture & Stack
- **Streaming Path:** Cloud Run Job (`services/event_simulator`) -> Cloud Pub/Sub -> Dataflow Streaming Flex Template (Apache Beam 2.61, `STREAMING_INSERTS`) -> BigQuery `raw.clickstream_events` + GCS Dead-Letter Queue (`-dev-dlq`).
- **Batch Path:** GCS Landing (`-dev-landing`) -> Cloud Composer 3 (`ecommerce_daily_reconciliation` DAG) -> Dataflow Batch Flex Template (`orders-batch`) -> BigQuery `staging` -> `curated.orders` (`MERGE`) -> `mart.daily_funnel_reconciliation`.
- **Data Quality Gates:** Pre-merge staging assertions (`orchestration/sql/dq_checks.sql`) and post-reconciliation `BigQueryCheckOperator` gate (`orchestration/sql/mart_dq_checks.sql`).
- **Infrastructure as Code:** 7 modular Terraform modules (`iam`, `data_lake`, `pubsub`, `warehouse`, `producer`, `composer`, `monitoring`) backed by versioned remote GCS state (`infra/environments/dev/backend.tf`).
- **CI/CD & Tooling:** Keyless GitHub Actions via GCP Workload Identity Federation (`.github/workflows/ci-cd.yml`), Cloud Monitoring dashboard + alerts, and DLQ inspect/replay CLI (`scripts/dlq_manager.py`).

## Quickstart & Operations
- **Validate locally:** `ruff check . && pytest && terraform fmt -check -recursive infra/`
- **Deploy infra:** `(cd infra/environments/dev && terraform init && terraform apply -var="project_id=$PROJECT_ID")`
- **Build & sync:** `make build-streaming-template && make build-batch-template && make sync-dags`
- **Run pipelines:** `make start-streaming-job && make run-producer`
- **Inspect / replay DLQ:** `make inspect-dlq` | `python3 scripts/dlq_manager.py --project-id "$PROJECT_ID" replay --stream clickstream`
- **Stop & teardown:** `make stop-streaming-job` | `(cd infra/environments/dev && terraform destroy -var="project_id=$PROJECT_ID")`
