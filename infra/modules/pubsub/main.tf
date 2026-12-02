variable "env" { type = string }

resource "google_pubsub_topic" "clickstream" {
  name                       = "clickstream-events-${var.env}"
  message_retention_duration = "86400s"
}

resource "google_pubsub_subscription" "clickstream_dataflow_sub" {
  name                       = "clickstream-events-dataflow-sub-${var.env}"
  topic                      = google_pubsub_topic.clickstream.id
  ack_deadline_seconds       = 60
  retain_acked_messages      = false
  message_retention_duration = "86400s"

  expiration_policy {
    ttl = "" # Never expire subscription
  }
}

output "topic_id" { value = google_pubsub_topic.clickstream.id }
output "subscription_id" { value = google_pubsub_subscription.clickstream_dataflow_sub.id }