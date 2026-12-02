PROJECT_ID ?= $(shell gcloud config get-value project)
REGION ?= asia-south1
ENV ?= dev
REPO_NAME ?= data-platform-repo
GIT_SHA ?= $(shell git rev-parse --short HEAD)

.PHONY: lint test build-producer deploy-infra destroy-infra

lint:
	ruff check .

test:
	pytest -v

build-producer:
	gcloud builds submit producers/event_simulator \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/event-simulator:$(GIT_SHA) \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/event-simulator:latest

deploy-infra:
	cd infra/environments/$(ENV) && terraform init && terraform apply -var="project_id=$(PROJECT_ID)"

destroy-infra:
	cd infra/environments/$(ENV) && terraform destroy -var="project_id=$(PROJECT_ID)"

build-streaming-template:
	gcloud builds submit pipelines/dataflow/clickstream_streaming \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/clickstream-streaming:$(GIT_SHA)
	gcloud dataflow flex-template build gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/clickstream_streaming.json \
		--image $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/clickstream-streaming:$(GIT_SHA) \
		--sdk-language PYTHON \
		--metadata-file pipelines/dataflow/clickstream_streaming/metadata.json

start-streaming-job:
	gcloud dataflow flex-template run "clickstream-streaming-$(ENV)" \
		--template-file-gcs-location gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/clickstream_streaming.json \
		--region $(REGION) \
		--service-account-email sa-dataflow-$(ENV)@$(PROJECT_ID).iam.gserviceaccount.com \
		--staging-location gs://$(PROJECT_ID)-$(ENV)-temp/staging \
		--temp-location gs://$(PROJECT_ID)-$(ENV)-temp/temp \
		--max-workers 1 \
		--worker-machine-type e2-standard-2 \
		--additional-experiments enable_streaming_engine \
		--parameters input_subscription=projects/$(PROJECT_ID)/subscriptions/clickstream-events-dataflow-sub-$(ENV) \
		--parameters output_table=$(PROJECT_ID):raw.clickstream_events \
		--parameters dlq_bucket_prefix=gs://$(PROJECT_ID)-$(ENV)-dlq/clickstream/

build-batch-template:
	gcloud builds submit pipelines/dataflow/orders_batch \
		--tag $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/orders-batch:$(GIT_SHA)
	gcloud dataflow flex-template build gs://$(PROJECT_ID)-$(ENV)-artifacts/templates/orders_batch.json \
		--image $(REGION)-docker.pkg.dev/$(PROJECT_ID)/$(REPO_NAME)/orders-batch:$(GIT_SHA) \
		--sdk-language PYTHON \
		--metadata-file pipelines/dataflow/orders_batch/metadata.json

sync-dags:
	$(eval COMPOSER_DAGS_DIR := $(shell cd infra/environments/$(ENV) && terraform output -raw composer_dag_gcs_prefix))
	gcloud storage rsync --recursive --delete-unmatched-destination-objects orchestration/dags/ $(COMPOSER_DAGS_DIR)/
	gcloud storage rsync --recursive --delete-unmatched-destination-objects orchestration/sql/ $(COMPOSER_DAGS_DIR)/sql/

run-producer:
	gcloud run jobs execute ecommerce-event-simulator-$(ENV) --region $(REGION) --wait

stop-streaming-job:
	$(eval JOB_ID := $(shell gcloud dataflow jobs list --region=$(REGION) --filter="name=clickstream-streaming-$(ENV) AND state=Running" --format="value(id)"))
	gcloud dataflow jobs drain $(JOB_ID) --region=$(REGION)
