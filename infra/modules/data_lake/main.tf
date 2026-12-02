variable "project_id" { type = string }
variable "region" { type = string }
variable "env" { type = string }

locals {
  buckets = ["landing", "archive", "dlq", "artifacts", "temp"]
}

resource "google_storage_bucket" "lake" {
  for_each                    = toset(local.buckets)
  name                        = "${var.project_id}-${var.env}-${each.value}"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = var.env == "dev" ? true : false

  lifecycle_rule {
    condition {
      age = each.value == "temp" ? 3 : 90
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_artifact_registry_repository" "containers" {
  location      = var.region
  repository_id = "data-platform-repo"
  description   = "Docker images for Cloud Run producers and Dataflow Flex Templates"
  format        = "DOCKER"
}

output "bucket_names" {
  value = { for k, v in google_storage_bucket.lake : k => v.name }
}