variable "project_id" { type = string }
variable "region" { type = string }
variable "env" { type = string }
variable "producer_sa_email" { type = string }
variable "pubsub_topic_name" { type = string }
variable "landing_bucket_name" { type = string }
variable "producer_image" {
  type    = string
  default = "us-docker.pkg.dev/cloudrun/container/job:latest"
}

resource "google_cloud_run_v2_job" "event_simulator" {
  name                = "ecommerce-event-simulator-${var.env}"
  location            = var.region
  deletion_protection = false

  template {
    template {
      service_account = var.producer_sa_email
      max_retries     = 1
      timeout         = "300s"

      containers {
        image = var.producer_image

        env {
          name  = "GCP_PROJECT"
          value = var.project_id
        }
        env {
          name  = "PUBSUB_TOPIC"
          value = var.pubsub_topic_name
        }
        env {
          name  = "LANDING_BUCKET"
          value = var.landing_bucket_name
        }
        env {
          name  = "PRODUCER_MODE"
          value = "both"
        }
        env {
          name  = "NUM_SESSIONS"
          value = "250"
        }
      }
    }
  }
}

output "cloud_run_job_name" {
  value = google_cloud_run_v2_job.event_simulator.name
}
