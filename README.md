# GCP E-Commerce Data Platform (Streaming + Batch Medallion Architecture)

[![CI/CD — Lint, Test, Terraform & GCP Deploy](https://github.com/akum001/gcp-ecommerce-data-platform/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/akum001/gcp-ecommerce-data-platform/actions/workflows/ci-cd.yml)

An end-to-end, production-grade **real-time clickstream and daily batch order reconciliation platform** built on Google Cloud Platform (`asia-south1`). Engineered with modular Terraform (versioned remote GCS state), keyless GitHub Actions CI/CD (Workload Identity Federation), Apache Beam 2.61 Dataflow Flex Templates, Cloud Composer 3 orchestration, BigQuery medallion modeling with automated Data Quality gates, Dead-Letter Queue (DLQ) replay tooling, and Cloud Monitoring alerting.

---

## Architecture Overview

```text
                    +-------------------------------------------+
                    |     Cloud Run Job (Event Simulator)       |
                    |     producers/event_simulator/main.py     |
                    +---------------------+---------------------+
                                          |
                     +--------------------+--------------------+
                     | (Real-time JSON)                        | (Daily CSV Batches)
                     v                                         v
          +---------------------+                   +-----------------------+
          |    Cloud Pub/Sub    |                   |   GCS Landing Bucket  |
          |  clickstream-events |                   |  gs://<proj>-dev-     |
          +----------+----------+                   |       landing/orders/ |
                     |                              +-----------+-----------+
                     v                                          |
   +-----------------------------------+                        v
   |  Dataflow Streaming (Beam 2.61)   |         +--------------------------------+
   |  Flex Template (STREAMING_INSERTS)|         |  Cloud Composer 3 (Airflow)    |
   +-----------------+-----------------+         |  ecommerce_daily_reconciliation|
                     |                           +---------------+----------------+
          +----------+----------+                                |
          | (Valid)             | (Malformed)                    v
          v                     v                +--------------------------------+
  +-------------------+  +----------------+      | Dataflow Batch Flex Template   |
  |  BigQuery Raw     |  |  GCS DLQ       |      | orders-batch -> staging        |
  |  raw.clickstream_ |  |  -dev-dlq/     |      +---------------+----------------+
  |      events       |  +----------------+                      |
  +---------+---------+                                          v
            |                                    +--------------------------------+
            |                                    |  BigQuery Staging DQ Gate      |
            |                                    |  sql/dq_checks.sql             |
            |                                    |  + Idempotent MERGE curated   |
            |                                    +---------------+----------------+
            |                                                    |
            +------------------------+---------------------------+
                                     v
                    +---------------------------------+
                    |  BigQuery Mart Reconciliation   |
                    |  mart.daily_funnel_             |
                    |      reconciliation             |
                    |  + Post-Mart BigQueryCheck Gate |
                    |    (sql/mart_dq_checks.sql)     |
                    +---------------------------------+
```

---

## Key Engineering Highlights

* **Hybrid Streaming & Batch Ingestion:**
  * **Streaming Path:** Cloud Run Job (`producers/event_simulator`) publishes synthetic clickstream events (`page_view`, `add_to_cart`, `checkout_start`, `purchase`) to Cloud Pub/Sub (`clickstream-events-dev`). An Apache Beam 2.61 Dataflow Streaming Flex Template (`pipelines/dataflow/clickstream_streaming`) validates JSON payloads against an explicit `CLICKSTREAM_BQ_SCHEMA`, writes valid events to `raw.clickstream_events` via `STREAMING_INSERTS`, and routes malformed records to `gs://<project>-dev-dlq/clickstream/`.
  * **Batch Path:** Daily order CSV files land in `gs://<project>-dev-landing/orders/YYYY-MM-DD/` and trigger the `ecommerce_daily_reconciliation` DAG in Cloud Composer 3 using deferrable `GCSObjectsWithPrefixExistenceSensor`, launching a Dataflow Batch Flex Template (`pipelines/dataflow/orders_batch`) into `staging.orders_YYYYMMDD` (with rejected rows written to `gs://<project>-dev-dlq/orders/`).
* **Medallion Warehouse & Two-Stage Data Quality Gates:**
  * **Pre-Merge Gate:** `orchestration/sql/dq_checks.sql` validates row counts, null keys, and amount bounds in `staging.orders_YYYYMMDD` before executing an idempotent `MERGE` (`orchestration/sql/merge_curated_orders.sql`) into `curated.orders`.
  * **Post-Reconciliation Gate:** `orchestration/sql/build_conversion_mart.sql` joins `curated.orders` with `raw.clickstream_events` to materialize `mart.daily_funnel_reconciliation` (`total_visitors`, `total_paid_orders`, `matched_orders`, `untracked_orders`, `conversion_rate`), gated by Airflow `BigQueryCheckOperator` (`orchestration/sql/mart_dq_checks.sql`) before raw landing files are archived.
* **Modular Terraform & Versioned Remote GCS State:**
  * Provisioned across 7 reusable modules (`iam`, `data_lake`, `pubsub`, `warehouse`, `producer`, `composer`, `monitoring`) with state locking and object versioning configured in `infra/environments/dev/backend.tf`.
* **Keyless CI/CD via Workload Identity Federation (OIDC):**
  * `.github/workflows/ci-cd.yml` runs `ruff check .`, `pytest`, `terraform fmt -check -recursive infra/`, and `terraform validate` on every pull request and push. Merges to `main` authenticate via short-lived OIDC tokens (zero static service account JSON keys) to run `terraform plan`, build Dataflow Flex Templates via Kaniko, and sync DAGs/SQL to Cloud Composer 3.
* **Observability & Dead-Letter Queue (DLQ) Operations:**
  * `infra/modules/monitoring` provisions a Cloud Monitoring dashboard and alert policies for Pub/Sub unacked backlog age (`> 300s`), Dataflow system watermark lag (`> 120s`), and Cloud Composer DAG failures.
  * `scripts/dlq_manager.py` inspects GCS DLQ rejection reasons and safely replays fixed payloads (`--dry-run` by default).

---

## Repository Structure

```text
gcp-ecommerce-data-platform/
├── .github/
│   └── workflows/
│       └── ci-cd.yml                                      # Ruff, Pytest, Terraform Validate & OIDC GCP Deploy
├── infra/
│   ├── environments/
│   │   └── dev/
│   │       ├── backend.tf                                 # Remote GCS Terraform state backend config
│   │       ├── main.tf                                    # Root module wiring APIs & 7 infrastructure modules
│   │       └── variables.tf                               # Environment variables (project_id, region, alert_email)
│   └── modules/
│       ├── composer/main.tf                               # Cloud Composer 3 environment & GCS DAG bucket
│       ├── data_lake/main.tf                              # Landing, archive, DLQ, artifacts & temp GCS buckets
│       ├── iam/main.tf                                    # Least-privilege service accounts & IAM bindings
│       ├── monitoring/                                    # Cloud Monitoring dashboard & alert policies
│       │   ├── main.tf
│       │   ├── outputs.tf
│       │   └── variables.tf
│       ├── producer/main.tf                               # Cloud Run Job & Artifact Registry repository
│       ├── pubsub/main.tf                                 # Clickstream Pub/Sub topic & Dataflow subscription
│       └── warehouse/main.tf                              # BigQuery datasets (raw, staging, curated, mart) & tables
├── orchestration/
│   ├── dags/
│   │   ├── common/
│   │   │   └── callbacks.py                               # Structured Airflow task failure alert callbacks
│   │   └── ecommerce_reconciliation_dag.py                # Daily batch reconciliation & DQ-gated Airflow DAG
│   ├── sql/
│   │   ├── build_conversion_mart.sql                      # Clickstream-to-order attribution & mart aggregation
│   │   ├── dq_checks.sql                                  # Pre-merge staging BigQuery data quality assertions
│   │   ├── mart_dq_checks.sql                             # Post-reconciliation BigQueryCheckOperator gate
│   │   └── merge_curated_orders.sql                       # Idempotent BigQuery MERGE into curated.orders
│   └── tests/
│       └── test_dag_integrity.py                          # DAG parse, task topology & SQL include tests
├── pipelines/
│   └── dataflow/
│       ├── clickstream_streaming/                         # Beam 2.61 streaming Pub/Sub -> BigQuery + DLQ
│       │   ├── Dockerfile
│       │   ├── cloudbuild.yaml
│       │   ├── metadata.json
│       │   ├── requirements.txt
│       │   ├── src/
│       │   │   ├── main.py
│       │   │   └── transforms.py
│       │   └── tests/
│       │       └── test_transforms.py
│       └── orders_batch/                                  # Beam 2.61 batch GCS CSV -> BigQuery staging + DLQ
│           ├── Dockerfile
│           ├── cloudbuild.yaml
│           ├── metadata.json
│           ├── requirements.txt
│           ├── src/
│           │   ├── main.py
│           │   └── transforms.py
│           └── tests/
│               └── test_transforms.py
├── producers/
│   └── event_simulator/                                   # Cloud Run synthetic clickstream & order generator
│       ├── Dockerfile
│       ├── main.py
│       └── requirements.txt
├── scripts/
│   └── dlq_manager.py                                     # CLI tool to inspect & replay GCS DLQ records
├── tests/
│   ├── test_dlq_manager.py                                # Unit tests for DLQ parser & replay payload extractor
│   └── test_mart_dq_and_dag.py                            # Unit tests for post-reconciliation DQ SQL & DAG wiring
├── GCP E-Commerce Data Platform - Complete Engineering Handbook.pdf
├── Project_start_guide.pdf
├── Makefile                                               # Build, deploy, run, inspect-dlq & teardown targets
├── pyproject.toml                                         # Ruff linter & Pytest configuration
└── requirements-dev.txt                                   # Local development & CI test dependencies
```

---

## Quickstart & Operations

### 1. Local Validation
```bash
ruff check .
pytest
terraform fmt -check -recursive infra/
(cd infra/environments/dev && terraform init -backend=false && terraform validate)
```

### 2. Provision Infrastructure & Deploy Artifacts
```bash
export PROJECT_ID=$(gcloud config get-value project)

# Provision GCP infrastructure (state stored in gs://${PROJECT_ID}-tfstate)
(cd infra/environments/dev && terraform init && terraform apply -var="project_id=${PROJECT_ID}")

# Build Dataflow Flex Templates via Kaniko & sync Airflow DAGs/SQL to Cloud Composer 3
make build-streaming-template
make build-batch-template
make sync-dags
```

### 3. Execute Streaming & Batch Pipelines
```bash
# Start streaming Dataflow job and publish synthetic clickstream + order batch
make start-streaming-job
make run-producer

# Trigger daily reconciliation DAG in Cloud Composer 3
gcloud composer environments run ecommerce-composer-dev \
  --location asia-south1 \
  dags trigger -- ecommerce_daily_reconciliation
```

### 4. Inspect & Replay Dead-Letter Queue (DLQ) Records
```bash
# Summarize DLQ failure counts and sample payloads
make inspect-dlq

# Dry-run replay for rejected clickstream events (append --execute to publish to Pub/Sub)
python3 scripts/dlq_manager.py --project-id "${PROJECT_ID}" replay --stream clickstream
```

### 5. Cost-Saving Cleanup & Teardown
```bash
# Drain streaming Dataflow workers immediately after testing
make stop-streaming-job

# Full infrastructure teardown when inactive (eliminates Cloud Composer 3 hourly billing)
(cd infra/environments/dev && terraform destroy -var="project_id=${PROJECT_ID}")
```
