variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "env" {
  description = "Environment name (e.g., dev, prod)"
  type        = string
}

variable "subscription_name" {
  description = "Pub/Sub subscription ID for clickstream Dataflow consumer"
  type        = string
}

variable "streaming_job_name" {
  description = "Dataflow streaming job name"
  type        = string
}

variable "composer_env_name" {
  description = "Cloud Composer 3 environment name"
  type        = string
}

variable "alert_email" {
  description = "Optional email address for Cloud Monitoring alert notifications"
  type        = string
  default     = ""
}
