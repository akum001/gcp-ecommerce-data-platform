terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.12.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

locals {
  required_apis = [
    "iam.googleapis.com",
    "compute.googleapis.com",
    "storage.googleapis.com",
    "bigquery.googleapis.com",
    "pubsub.googleapis.com",
    "dataflow.googleapis.com",
    "composer.googleapis.com",
    "run.googleapis.com",
    "cloudbuild.googleapis.com",
    "artifactregistry.googleapis.com",
    "monitoring.googleapis.com",
  ]
}

resource "google_project_service" "apis" {
  for_each           = toset(local.required_apis)
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

module "iam" {
  source     = "../../modules/iam"
  project_id = var.project_id
  env        = var.env
  depends_on = [google_project_service.apis]
}

module "data_lake" {
  source     = "../../modules/data_lake"
  project_id = var.project_id
  region     = var.region
  env        = var.env
  depends_on = [google_project_service.apis]
}

module "pubsub" {
  source     = "../../modules/pubsub"
  env        = var.env
  depends_on = [google_project_service.apis]
}

module "warehouse" {
  source     = "../../modules/warehouse"
  project_id = var.project_id
  region     = var.region
  depends_on = [google_project_service.apis]
}

module "producer" {
  source              = "../../modules/producer"
  project_id          = var.project_id
  region              = var.region
  env                 = var.env
  producer_sa_email   = module.iam.producer_sa_email
  pubsub_topic_name   = "clickstream-events-${var.env}"
  landing_bucket_name = module.data_lake.bucket_names["landing"]
  producer_image      = var.producer_image
  depends_on          = [module.iam, module.data_lake, module.pubsub]
}

module "composer" {
  source            = "../../modules/composer"
  project_id        = var.project_id
  region            = var.region
  env               = var.env
  composer_sa_email = module.iam.composer_sa_email
  depends_on        = [module.iam]
}

module "monitoring" {
  source             = "../../modules/monitoring"
  project_id         = var.project_id
  env                = var.env
  subscription_name  = "clickstream-events-dataflow-sub-${var.env}"
  streaming_job_name = "clickstream-streaming-${var.env}"
  composer_env_name  = "ecommerce-composer-${var.env}"
  alert_email        = var.alert_email
  depends_on         = [google_project_service.apis, module.pubsub, module.composer]
}

output "composer_dag_gcs_prefix" {
  value = module.composer.composer_dag_gcs_prefix
}

output "airflow_uri" {
  value = module.composer.airflow_uri
}

output "cloud_run_job_name" {
  value = module.producer.cloud_run_job_name
}

output "monitoring_dashboard_id" {
  value = module.monitoring.dashboard_id
}
