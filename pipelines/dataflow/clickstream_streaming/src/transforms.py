import json
from datetime import UTC, datetime

import apache_beam as beam
from apache_beam import pvalue

VALID_EVENT_TYPES = {"page_view", "add_to_cart", "checkout_start", "checkout_complete"}
REQUIRED_FIELDS = {"event_id", "session_id", "event_type", "event_timestamp"}


class ParseAndValidateClickstreamFn(beam.DoFn):
    """Parses raw Pub/Sub bytes into validated BigQuery rows or routes errors to DLQ."""

    DLQ_TAG = "dead_letter"

    def process(self, element: bytes):
        raw_str = element.decode("utf-8", errors="replace")
        try:
            record = json.loads(raw_str)
            if not isinstance(record, dict):
                raise ValueError("Payload is not a JSON object")

            missing = REQUIRED_FIELDS - record.keys()
            if missing:
                raise ValueError(f"Missing required fields: {sorted(missing)}")

            if record["event_type"] not in VALID_EVENT_TYPES:
                raise ValueError(f"Invalid event_type: {record['event_type']}")

            parsed_ts = datetime.fromisoformat(record["event_timestamp"].replace("Z", "+00:00"))
            normalized_ts = parsed_ts.astimezone(UTC).isoformat()

            clean_row = {
                "event_id": str(record["event_id"]),
                "session_id": str(record["session_id"]),
                "user_id": str(record["user_id"]) if record.get("user_id") else None,
                "event_type": str(record["event_type"]),
                "product_id": str(record["product_id"]) if record.get("product_id") else None,
                "page_url": str(record["page_url"]) if record.get("page_url") else None,
                "event_timestamp": normalized_ts,
                "ingested_at": datetime.now(UTC).isoformat(),
            }
            yield clean_row

        except Exception as exc:
            dlq_record = json.dumps(
                {
                    "error_reason": str(exc),
                    "failed_at": datetime.now(UTC).isoformat(),
                    "raw_payload": raw_str,
                }
            )
            yield pvalue.TaggedOutput(self.DLQ_TAG, dlq_record)
