import argparse
import logging

import apache_beam as beam
from apache_beam.io.fileio import WriteToFiles
from apache_beam.io.gcp.bigquery_tools import RetryStrategy
from apache_beam.options.pipeline_options import PipelineOptions, SetupOptions, StandardOptions
from apache_beam.transforms.window import FixedWindows
from src.transforms import ParseAndValidateClickstreamFn

CLICKSTREAM_BQ_SCHEMA = {
    "fields": [
        {"name": "event_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "session_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "user_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "event_type", "type": "STRING", "mode": "REQUIRED"},
        {"name": "product_id", "type": "STRING", "mode": "NULLABLE"},
        {"name": "category", "type": "STRING", "mode": "NULLABLE"},
        {"name": "price", "type": "NUMERIC", "mode": "NULLABLE"},
        {"name": "event_timestamp", "type": "TIMESTAMP", "mode": "REQUIRED"},
        {"name": "ingested_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
    ]
}


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_subscription", required=True)
    parser.add_argument("--output_table", required=True)
    parser.add_argument("--dlq_bucket_prefix", required=True)
    known_args, pipeline_args = parser.parse_known_args(argv)

    pipeline_options = PipelineOptions(pipeline_args)
    pipeline_options.view_as(SetupOptions).save_main_session = True
    pipeline_options.view_as(StandardOptions).streaming = True

    with beam.Pipeline(options=pipeline_options) as pipeline:
        parsed = (
            pipeline
            | "ReadFromPubSub"
            >> beam.io.ReadFromPubSub(
                subscription=known_args.input_subscription,
                id_label="event_id",
            )
            | "ParseAndValidate"
            >> beam.ParDo(ParseAndValidateClickstreamFn()).with_outputs(
                ParseAndValidateClickstreamFn.DLQ_TAG,
                main="valid_events",
            )
        )

        (
            parsed.valid_events
            | "WriteValidToBigQuery"
            >> beam.io.WriteToBigQuery(
                table=known_args.output_table,
                schema=CLICKSTREAM_BQ_SCHEMA,
                method=beam.io.WriteToBigQuery.Method.STREAMING_INSERTS,
                insert_retry_strategy=RetryStrategy.RETRY_ON_TRANSIENT_ERROR,
                write_disposition=beam.io.BigQueryDisposition.WRITE_APPEND,
                create_disposition=beam.io.BigQueryDisposition.CREATE_NEVER,
            )
        )

        (
            parsed[ParseAndValidateClickstreamFn.DLQ_TAG]
            | "WindowDLQ" >> beam.WindowInto(FixedWindows(60))
            | "WriteDLQToGCS"
            >> WriteToFiles(
                path=known_args.dlq_bucket_prefix,
                shards=1,
                max_writers_per_bundle=1,
            )
        )


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.INFO)
    run()
