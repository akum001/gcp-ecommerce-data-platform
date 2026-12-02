import json

import apache_beam as beam
from apache_beam.testing.test_pipeline import TestPipeline
from apache_beam.testing.util import assert_that, equal_to

from pipelines.dataflow.clickstream_streaming.src.transforms import (
    ParseAndValidateClickstreamFn,
)


def test_parse_valid_and_invalid_clickstream():
    valid_payload = json.dumps(
        {
            "event_id": "evt-001",
            "session_id": "sess-123",
            "user_id": "usr-456",
            "event_type": "add_to_cart",
            "product_id": "prod-789",
            "page_url": "https://shop.example.com/p/prod-789",
            "event_timestamp": "2026-12-02T10:15:00+00:00",
        }
    ).encode("utf-8")

    bad_ts_payload = json.dumps(
        {
            "event_id": "evt-002",
            "session_id": "sess-123",
            "event_type": "page_view",
            "event_timestamp": "INVALID_TIMESTAMP",
        }
    ).encode("utf-8")

    corrupt_json_payload = b"{not-valid-json"

    with TestPipeline() as p:
        results = (
            p
            | beam.Create([valid_payload, bad_ts_payload, corrupt_json_payload])
            | beam.ParDo(ParseAndValidateClickstreamFn()).with_outputs(
                ParseAndValidateClickstreamFn.DLQ_TAG,
                main="valid",
            )
        )

        valid_ids = results.valid | "ExtractValidIDs" >> beam.Map(lambda r: r["event_id"])
        dlq_count = results[ParseAndValidateClickstreamFn.DLQ_TAG] | beam.combiners.Count.Globally()

        assert_that(valid_ids, equal_to(["evt-001"]), label="AssertValidRecord")
        assert_that(dlq_count, equal_to([2]), label="AssertDLQCount")
