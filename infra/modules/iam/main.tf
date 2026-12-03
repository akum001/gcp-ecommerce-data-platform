variable "project_id" { type = string }
variable "env" { type = string }

resource "google_service_account" "producer" {
  account_id   = "sa-producer-${var.env}"
  display_name = "Event Simulator Producer (${var.env})"
}

resource "google_service_account" "dataflow_worker" {
  account_id   = "sa-dataflow-${var.env}"
  display_name = "Dataflow Worker SA (${var.env})"
}

resource "google_service_account" "composer" {
  account_id   = "sa-composer-${var.env}"
  display_name = "Cloud Composer 3 SA (${var.env})"
}

locals {
  producer_roles = [
    "roles/pubsub.publisher",
    "roles/storage.objectCreator",
  ]
  dataflow_roles = [
    "roles/dataflow.worker",
    "roles/pubsub.subscriber",
    "roles/pubsub.viewer",
    "roles/storage.objectAdmin",
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/artifactregistry.reader",
  ]
  composer_roles = [
    "roles/composer.worker",
    "roles/dataflow.admin",
    "roles/iam.serviceAccountUser",
    "roles/bigquery.dataEditor",
    "roles/bigquery.jobUser",
    "roles/storage.objectAdmin",
  ]
}

resource "google_project_iam_member" "producer_iam" {
  for_each = toset(local.producer_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.producer.email}"
}

resource "google_project_iam_member" "dataflow_iam" {
  for_each = toset(local.dataflow_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.dataflow_worker.email}"
}

resource "google_project_iam_member" "composer_iam" {
  for_each = toset(local.composer_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.composer.email}"
}

output "producer_sa_email" { value = google_service_account.producer.email }
output "dataflow_sa_email" { value = google_service_account.dataflow_worker.email }
output "composer_sa_email" { value = google_service_account.composer.email }
data "google_project" "current" {
  project_id = var.project_id
}

locals {
  default_compute_sa = "${data.google_project.current.number}-compute@developer.gserviceaccount.com"
  cloudbuild_roles = [
    "roles/cloudbuild.builds.builder",
    "roles/storage.admin",
    "roles/artifactregistry.writer",
    "roles/logging.logWriter",
  ]
}

resource "google_project_iam_member" "cloudbuild_compute_sa" {
  for_each = toset(local.cloudbuild_roles)
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${local.default_compute_sa}"
}
