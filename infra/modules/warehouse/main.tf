variable "project_id" { type = string }
variable "region" { type = string }

locals {
  datasets = ["raw", "staging", "curated", "mart"]
}

resource "google_bigquery_dataset" "datasets" {
  for_each   = toset(local.datasets)
  dataset_id = each.value
  location   = var.region
}

resource "google_bigquery_table" "raw_clickstream" {
  dataset_id          = google_bigquery_dataset.datasets["raw"].dataset_id
  table_id            = "clickstream_events"
  deletion_protection = false

  time_partitioning {
    type  = "DAY"
    field = "event_timestamp"
  }
  clustering = ["event_type", "session_id"]

  schema = jsonencode([
    { name = "event_id", type = "STRING", mode = "REQUIRED" },
    { name = "session_id", type = "STRING", mode = "REQUIRED" },
    { name = "user_id", type = "STRING", mode = "NULLABLE" },
    { name = "event_type", type = "STRING", mode = "REQUIRED" },
    { name = "product_id", type = "STRING", mode = "NULLABLE" },
    { name = "page_url", type = "STRING", mode = "NULLABLE" },
    { name = "event_timestamp", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "ingested_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}

resource "google_bigquery_table" "curated_orders" {
  dataset_id          = google_bigquery_dataset.datasets["curated"].dataset_id
  table_id            = "orders"
  deletion_protection = false

  time_partitioning {
    type  = "DAY"
    field = "order_timestamp"
  }
  clustering = ["order_status", "user_id"]

  schema = jsonencode([
    { name = "order_id", type = "STRING", mode = "REQUIRED" },
    { name = "session_id", type = "STRING", mode = "REQUIRED" },
    { name = "user_id", type = "STRING", mode = "REQUIRED" },
    { name = "order_status", type = "STRING", mode = "REQUIRED" },
    { name = "total_amount", type = "NUMERIC", mode = "REQUIRED" },
    { name = "currency", type = "STRING", mode = "REQUIRED" },
    { name = "order_timestamp", type = "TIMESTAMP", mode = "REQUIRED" },
    { name = "updated_at", type = "TIMESTAMP", mode = "REQUIRED" }
  ])
}