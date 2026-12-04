variable "project_id" { type = string }
variable "region" { type = string }
variable "env" { type = string }
variable "composer_sa_email" { type = string }

resource "google_composer_environment" "composer_env" {
  name   = "ecommerce-composer-${var.env}"
  region = var.region

  config {
    software_config {
      image_version = "composer-3-airflow-2.11.1"

      env_variables = {
        ENV                   = var.env
        DATA_PLATFORM_PROJECT = var.project_id
        GCP_REGION            = var.region
      }

      airflow_config_overrides = {
        core-dags_are_paused_at_creation = "False"
        core-max_active_runs_per_dag     = "1"
      }
    }

    environment_size = "ENVIRONMENT_SIZE_SMALL"

    node_config {
      service_account = var.composer_sa_email
    }
  }
}

output "composer_dag_gcs_prefix" {
  value = google_composer_environment.composer_env.config[0].dag_gcs_prefix
}

output "airflow_uri" {
  value = google_composer_environment.composer_env.config[0].airflow_uri
}
