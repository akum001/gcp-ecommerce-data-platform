resource "google_monitoring_notification_channel" "email" {
  count        = var.alert_email != "" ? 1 : 0
  project      = var.project_id
  display_name = "Data Platform On-Call (${var.env})"
  type         = "email"

  labels = {
    email_address = var.alert_email
  }
}

locals {
  notification_channels = var.alert_email != "" ? [google_monitoring_notification_channel.email[0].name] : []
}

resource "google_monitoring_alert_policy" "pubsub_backlog_age" {
  project      = var.project_id
  display_name = "[${upper(var.env)}] Pub/Sub Clickstream Backlog Age > 5m"
  combiner     = "OR"

  conditions {
    display_name = "Oldest unacked message age exceeds 300s"
    condition_threshold {
      filter          = "resource.type = \"pubsub_subscription\" AND resource.labels.subscription_id = \"${var.subscription_name}\" AND metric.type = \"pubsub.googleapis.com/subscription/oldest_unacked_message_age\""
      duration        = "180s"
      comparison      = "COMPARISON_GT"
      threshold_value = 300

      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_MAX"
      }
    }
  }

  notification_channels = local.notification_channels

  alert_strategy {
    auto_close = "1800s"
  }
}

resource "google_monitoring_alert_policy" "dataflow_system_lag" {
  project      = var.project_id
  display_name = "[${upper(var.env)}] Dataflow Streaming System Lag > 2m"
  combiner     = "OR"

  conditions {
    display_name = "Dataflow system watermark lag exceeds 120s"
    condition_threshold {
      filter          = "resource.type = \"dataflow_job\" AND resource.labels.job_name = \"${var.streaming_job_name}\" AND metric.type = \"dataflow.googleapis.com/job/system_lag\""
      duration        = "180s"
      comparison      = "COMPARISON_GT"
      threshold_value = 120

      aggregations {
        alignment_period   = "60s"
        per_series_aligner = "ALIGN_MAX"
      }
    }
  }

  notification_channels = local.notification_channels

  alert_strategy {
    auto_close = "1800s"
  }
}

resource "google_monitoring_alert_policy" "composer_dag_failure" {
  project      = var.project_id
  display_name = "[${upper(var.env)}] Cloud Composer DAG Failure (${var.composer_env_name})"
  combiner     = "OR"

  conditions {
    display_name = "Airflow DAG run failed"
    condition_threshold {
      filter          = "resource.type = \"cloud_composer_environment\" AND resource.labels.environment_name = \"${var.composer_env_name}\" AND metric.type = \"composer.googleapis.com/environment/dag_run/count\" AND metric.labels.state = \"failed\""
      duration        = "0s"
      comparison      = "COMPARISON_GT"
      threshold_value = 0

      aggregations {
        alignment_period     = "300s"
        per_series_aligner   = "ALIGN_DELTA"
        cross_series_reducer = "REDUCE_SUM"
      }
    }
  }

  notification_channels = local.notification_channels

  alert_strategy {
    auto_close = "3600s"
  }
}

resource "google_monitoring_dashboard" "platform_overview" {
  project = var.project_id
  dashboard_json = jsonencode({
    displayName = "E-Commerce Data Platform (${upper(var.env)})"
    gridLayout = {
      columns = 2
      widgets = [
        {
          title = "Pub/Sub Unacked Message Age (s)"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"pubsub_subscription\" AND resource.labels.subscription_id=\"${var.subscription_name}\" AND metric.type=\"pubsub.googleapis.com/subscription/oldest_unacked_message_age\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_MAX"
                  }
                }
              }
            }]
          }
        },
        {
          title = "Dataflow Streaming System Lag (s)"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"dataflow_job\" AND resource.labels.job_name=\"${var.streaming_job_name}\" AND metric.type=\"dataflow.googleapis.com/job/system_lag\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_MAX"
                  }
                }
              }
            }]
          }
        },
        {
          title = "Dataflow Elements Added (Throughput)"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"dataflow_job\" AND resource.labels.job_name=\"${var.streaming_job_name}\" AND metric.type=\"dataflow.googleapis.com/job/element_count\""
                  aggregation = {
                    alignmentPeriod  = "60s"
                    perSeriesAligner = "ALIGN_RATE"
                  }
                }
              }
            }]
          }
        },
        {
          title = "Cloud Composer DAG Runs by State"
          xyChart = {
            dataSets = [{
              timeSeriesQuery = {
                timeSeriesFilter = {
                  filter = "resource.type=\"cloud_composer_environment\" AND resource.labels.environment_name=\"${var.composer_env_name}\" AND metric.type=\"composer.googleapis.com/environment/dag_run/count\""
                  aggregation = {
                    alignmentPeriod  = "300s"
                    perSeriesAligner = "ALIGN_DELTA"
                  }
                }
              }
            }]
          }
        }
      ]
    }
  })
}
