variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP Region"
  type        = string
  default     = "asia-south1"
}

variable "env" {
  description = "Deployment environment"
  type        = string
  default     = "dev"
}

variable "producer_image" {
  description = "Container image URI for the Cloud Run event simulator"
  type        = string
  default     = "us-docker.pkg.dev/cloudrun/container/job:latest"
}

variable "alert_email" {
  description = "Optional email address for Cloud Monitoring alert notifications"
  type        = string
  default     = ""
}
