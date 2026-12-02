import apache_beam as beam
from apache_beam.testing.test_pipeline import TestPipeline
from apache_beam.testing.util import assert_that, equal_to

from pipelines.dataflow.orders_batch.src.transforms import ParseAndValidateOrderCsvFn


def test_parse_valid_and_invalid_orders():
    csv_lines = [
        "order_id,session_id,user_id,order_status,total_amount,currency,order_timestamp",
        "ord_001,sess_100,usr_50,PAID,149.50,INR,2026-12-02T11:00:00+00:00",
        "ord_002,sess_101,usr_51,PAID,-99.99,INR,2026-12-02T11:05:00+00:00",
        "ord_003,sess_102,usr_52,UNKNOWN_STATUS,50.00,INR,2026-12-02T11:10:00+00:00",
        "corrupt_line_missing_columns",
    ]

    with TestPipeline() as p:
        results = (
            p
            | beam.Create(csv_lines)
            | beam.ParDo(ParseAndValidateOrderCsvFn()).with_outputs(
                ParseAndValidateOrderCsvFn.DLQ_TAG,
                main="valid",
            )
        )

        valid_ids = results.valid | "ExtractOrderIDs" >> beam.Map(lambda r: r["order_id"])
        dlq_count = results[ParseAndValidateOrderCsvFn.DLQ_TAG] | beam.combiners.Count.Globally()

        assert_that(valid_ids, equal_to(["ord_001"]), label="AssertValidOrder")
        assert_that(dlq_count, equal_to([3]), label="AssertOrderDLQCount")
