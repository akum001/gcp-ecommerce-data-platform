output "dashboard_id" {
  description = "Cloud Monitoring Dashboard ID"
  value       = google_monitoring_dashboard.platform_overview.id
}

output "alert_policy_ids" {
  description = "Map of Cloud Monitoring Alert Policy IDs"
  value = {
    pubsub_backlog_age   = google_monitoring_alert_policy.pubsub_backlog_age.id
    dataflow_system_lag  = google_monitoring_alert_policy.dataflow_system_lag.id
    composer_dag_failure = google_monitoring_alert_policy.composer_dag_failure.id
  }
}
