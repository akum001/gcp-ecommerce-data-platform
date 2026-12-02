import argparse
import logging

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions, SetupOptions
from src.transforms import ParseAndValidateOrderCsvFn

STAGING_BQ_SCHEMA = {
    "fields": [
        {"name": "order_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "session_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "user_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "order_status", "type": "STRING", "mode": "REQUIRED"},
        {"name": "total_amount", "type": "NUMERIC", "mode": "REQUIRED"},
        {"name": "currency", "type": "STRING", "mode": "REQUIRED"},
        {"name": "order_timestamp", "type": "TIMESTAMP", "mode": "REQUIRED"},
        {"name": "loaded_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
    ]
}


def run(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input_path", required=True)
    parser.add_argument("--output_table", required=True)
    parser.add_argument("--dlq_path", required=True)
    known_args, pipeline_args = parser.parse_known_args(argv)

    pipeline_options = PipelineOptions(pipeline_args)
    pipeline_options.view_as(SetupOptions).save_main_session = True

    with beam.Pipeline(options=pipeline_options) as pipeline:
        parsed = (
            pipeline
            | "ReadOrdersCSV" >> beam.io.ReadFromText(known_args.input_path)
            | "ParseAndValidateOrders"
            >> beam.ParDo(ParseAndValidateOrderCsvFn()).with_outputs(
                ParseAndValidateOrderCsvFn.DLQ_TAG,
                main="valid_orders",
            )
        )

        (
            parsed.valid_orders
            | "WriteStagingToBigQuery"
            >> beam.io.WriteToBigQuery(
                table=known_args.output_table,
                schema=STAGING_BQ_SCHEMA,
                write_disposition=beam.io.BigQueryDisposition.WRITE_TRUNCATE,
                create_disposition=beam.io.BigQueryDisposition.CREATE_IF_NEEDED,
            )
        )

        (
            parsed[ParseAndValidateOrderCsvFn.DLQ_TAG]
            | "WriteDLQToGCS"
            >> beam.io.WriteToText(
                file_path_prefix=known_args.dlq_path,
                file_name_suffix=".jsonl",
                num_shards=1,
            )
        )


if __name__ == "__main__":
    logging.getLogger().setLevel(logging.INFO)
    run()
