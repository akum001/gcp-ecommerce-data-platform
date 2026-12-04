PROJECT_ID ?= $(shell gcloud config get-value project)
REGION ?= asia-south1
ENV ?= dev
REPO_NAME ?= data-platform-repo
GIT_SHA ?= $(shell git rev-parse --short HEAD)
CB_STAGING ?= gs://$(PROJECT_ID)-$(ENV)-temp/cloudbuild-source

.PHONY: lint test build-producer build-streaming-template build-batch-template start-streaming-job stop-streaming-job sync-dags run-producer deploy-infra destroy-infra

lint:
	ruff check .

test:
	pytest -v

build-producer:
	gcloud builds submit producers/event_simulator \
		--gcs-source-staging-dir $(CB_STAGING) \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/event-simulator:$(GIT_SHA) \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/event-simulator:latest

build-streaming-template:
	gcloud builds submit pipelines/dataflow/clickstream_streaming \
		--gcs-source-staging-dir $(CB_STAGING) \
		--config pipelines/dataflow/clickstream_streaming/cloudbuild.yaml \
		--substitutions _IMAGE_URI=$(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/clickstream-streaming:$(GIT_SHA)
	gcloud dataflow flex-template build gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/clickstream_streaming.json \
		--image $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/clickstream-streaming:$(GIT_SHA) \
		--sdk-language PYTHON \
		--metadata-file pipelines/dataflow/clickstream_streaming/metadata.json

build-batch-template:
	gcloud builds submit pipelines/dataflow/orders_batch \
		--gcs-source-staging-dir $(CB_STAGING) \
		--config pipelines/dataflow/orders_batch/cloudbuild.yaml \
		--substitutions _IMAGE_URI=$(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/orders-batch:$(GIT_SHA)
	gcloud dataflow flex-template build gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/orders_batch.json \
		--image $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/orders-batch:$(GIT_SHA) \
		--sdk-language PYTHON \
		--metadata-file pipelines/dataflow/orders_batch/metadata.json

start-streaming-job:
	gcloud dataflow flex-template run "clickstream-streaming-$(ENV)" \
		--template-file-gcs-location gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/clickstream_streaming.json \
		--region $(REGION) \
		--service-account-email sa-dataflow-$(ENV)@$(PROJECT_ID).iam.gserviceaccount.com \
		--staging-location gs://$(PROJECT_ID)-$(ENV)-temp/staging \
		--temp-location gs://$(PROJECT_ID)-$(ENV)-temp/temp \
		--max-workers 1 \
		--worker-machine-type e2-standard-2 \
		--parameters sdk_container_image=$(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/clickstream-streaming:latest \
		--parameters input_subscription=projects/$(PROJECT_ID)/subscriptions/clickstream-events-dataflow-sub-$(ENV) \
		--parameters output_table=$(PROJECT_ID):raw.clickstream_events \
		--parameters dlq_bucket_prefix=gs://$(PROJECT_ID)-$(ENV)-dlq/clickstream/

stop-streaming-job:
	$(eval JOB_ID := $(shell gcloud dataflow jobs list --region=$(REGION) --filter="name=clickstream-streaming-$(ENV) AND state=Running" --format="value(id)"))
	gcloud dataflow jobs drain $(JOB_ID) --region=$(REGION)

sync-dags:
	$(eval COMPOSER_DAGS_DIR := $(shell cd infra/environments/$(ENV) && terraform output -raw composer_dag_gcs_prefix))
	gcloud storage rm -r $(COMPOSER_DAGS_DIR)sql 2>/dev/null || true
	gcloud storage rsync --recursive orchestration/dags $(COMPOSER_DAGS_DIR)
	gcloud storage rsync --recursive --delete-unmatched-destination-objects orchestration/sql $(COMPOSER_DAGS_DIR)/sql

run-producer:
	gcloud run jobs execute ecommerce-event-simulator-$(ENV) --region $(REGION) --wait

deploy-infra:
	cd infra/environments/$(ENV) && terraform init && terraform apply -var="project_id=$(PROJECT_ID)"

destroy-infra:
	cd infra/environments/$(ENV) && terraform destroy -var="project_id=$(PROJECT_ID)"

.PHONY: inspect-dlq replay-dlq
inspect-dlq:
	python3 scripts/dlq_manager.py --project-id $(PROJECT_ID) inspect --stream all

replay-dlq:
	python3 scripts/dlq_manager.py --project-id $(PROJECT_ID) replay --stream $(STREAM)
